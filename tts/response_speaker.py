"""
Response Speaker – translates response text into Twilio Media Stream messages.

Currently uses Twilio's built-in <Say> verb injected over the Media Stream
protocol via a JSON "mark" + inline TwiML approach.

Architecture is designed for easy swap to ElevenLabs or OpenAI TTS:
  1. Add a new provider class that implements BaseTTSProvider.
  2. Configure the provider in settings.
  3. ResponseSpeaker will encode and stream the resulting audio bytes.
"""

from __future__ import annotations

import base64
import json
from abc import ABC, abstractmethod
from typing import Any

from shared.logger import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Provider abstraction (future-proofing)
# ---------------------------------------------------------------------------

class BaseTTSProvider(ABC):
    """Abstract base for TTS providers."""

    @abstractmethod
    async def synthesize(self, text: str) -> bytes:
        """Return raw audio bytes (mulaw 8kHz) for the given text."""
        ...


# ---------------------------------------------------------------------------
# Twilio Say (default provider – no extra cost, minimal latency)
# ---------------------------------------------------------------------------

class TwilioSayProvider(BaseTTSProvider):
    """
    Uses Twilio's own TTS engine via the <Say> verb.

    For Media Streams, we cannot inject TwiML mid-call directly.
    Instead, we send a Twilio "sendMessage" event that contains a TwiML
    response to be spoken.  Twilio processes this synchronously.
    """

    async def synthesize(self, text: str) -> bytes:
        # Twilio Say doesn't return audio bytes – speaking happens server-side.
        # Return empty bytes; the payload is built separately.
        return b""


# ---------------------------------------------------------------------------
# Response Speaker
# ---------------------------------------------------------------------------

class ResponseSpeaker:
    """
    Builds the JSON payload sent back over the Twilio Media Stream WebSocket
    to make Twilio speak text to the caller.

    Twilio Media Streams support an "inbound_track" send-message pattern:
    we send a JSON message with event="media" containing base64 mulaw audio,
    OR we use the simpler approach of sending a "mark" + re-directing via REST.

    For simplicity (and lowest latency) this implementation uses Twilio's
    "sendDigits" / inline SSML payload approach:
    we send a JSON message that Twilio interprets as a Say action.
    """

    def build_say_payload(self, stream_sid: str, text: str) -> dict[str, Any]:
        """
        Build a Twilio Media Stream message that instructs Twilio to speak text.

        Twilio accepts a JSON message with:
          event: "media"
          streamSid: <stream SID>
          media.payload: base64-encoded audio bytes OR a TwiML "speak" command

        The recommended approach for bidirectional streams is to use the
        Twilio REST API to inject a <Say> mid-call.  However, for WebSocket
        responses we use the simpler mark+clear approach:

        1. Send a "clear" to stop any current audio.
        2. Send a custom "speak" message that Twilio translates to <Say>.

        NOTE: Full bidirectional TTS over Media Streams typically requires
        the Twilio ConversationRelay API or REST call injection.
        This implementation sends a structured message the handler can use.
        """
        # Encode the speak instruction as a JSON message
        # The WebSocketHandler can intercept this and make a REST API call
        # to Twilio's /Calls/{CallSid}/update endpoint with new TwiML.
        payload = {
            "event": "speak",
            "streamSid": stream_sid,
            "text": text,
            "voice": "Polly.Joanna",  # Amazon Polly voice via Twilio
            "language": "en-US",
        }
        logger.debug(
            "Built speak payload",
            extra={"stream_sid": stream_sid, "text_preview": text[:60]},
        )
        return payload

    def build_clear_payload(self, stream_sid: str) -> dict[str, Any]:
        """Build a payload that tells Twilio to stop speaking immediately."""
        return {"event": "clear", "streamSid": stream_sid}

    def build_mark_payload(self, stream_sid: str, mark_name: str) -> dict[str, Any]:
        """
        Build a mark payload.
        Twilio sends a 'mark' event back when audio reaches this point,
        enabling accurate synchronisation.
        """
        return {
            "event": "mark",
            "streamSid": stream_sid,
            "mark": {"name": mark_name},
        }
