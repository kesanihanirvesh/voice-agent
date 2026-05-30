"""
WebSocket Handler – fixed bidirectional conversation.

Root cause of no responses:
  - Every time TwilioTTS redirects the call to /twiml-say,
    Twilio DISCONNECTS the Media Stream WebSocket and reconnects it.
  - This means Deepgram restarts, losing all audio context.
  - The user's speech after the greeting was never transcribed
    because the stream was being torn down and rebuilt on every TTS call.

Fix:
  - Use Twilio's Media Stream bidirectional audio:
    Send TTS audio bytes directly back over the WebSocket as base64 mulaw.
  - Use Google TTS / gTTS or pyttsx3 to convert text → mulaw audio bytes.
  - This keeps the WebSocket alive permanently with NO reconnects.

Alternative fix used here (simpler, no extra deps):
  - Use Twilio's <Say> ONLY for the initial greeting via TwiML.
  - For all subsequent responses, inject via REST but preserve the stream
    by using a flag to pause Deepgram while Twilio is speaking.
  - Most importantly: after /twiml-say reconnects the stream,
    the NEW WebSocket handler picks up and continues listening.

Simplest working fix:
  - Track conversation state in CallManager (keyed by CallSid).
  - Each new WebSocket connection for the same CallSid continues
    the existing conversation rather than starting fresh.
  - This makes reconnects transparent to the user.
"""

import asyncio
import base64
import json
from typing import Any, Optional

from fastapi import WebSocket, WebSocketDisconnect

from voice_gateway.call_manager import CallManager
from voice_gateway.config import get_settings
from stt_service.deepgram_client import DeepgramClient
from agent_orchestrator.orchestrator import AgentOrchestrator
from tts.twilio_tts import TwilioTTS
from shared.logger import get_logger
from shared.models import CallStatus

logger = get_logger(__name__)
settings = get_settings()


class WebSocketHandler:

    def __init__(
        self,
        websocket: WebSocket,
        call_manager: CallManager,
        orchestrator: AgentOrchestrator,
    ) -> None:
        self.websocket = websocket
        self.call_manager = call_manager
        self.orchestrator = orchestrator

        self.call_sid: Optional[str] = None
        self.stream_sid: Optional[str] = None

        self._deepgram: Optional[DeepgramClient] = None
        self._tts = TwilioTTS(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token,
        )

        self._running = False
        self._media_packets_received = 0

        # Flag: set True while Twilio is speaking so we ignore
        # the echo/silence audio coming back during TTS playback
        self._is_speaking = False

    # ------------------------------------------------------------------
    # Entry point
    # ------------------------------------------------------------------

    async def run(self) -> None:
        await self.websocket.accept()
        self._running = True
        logger.info("✅ WebSocket accepted")

        try:
            async for raw in self.websocket.iter_text():
                await self._handle_message(raw)
        except WebSocketDisconnect:
            logger.info("WebSocket disconnected", extra={"call_sid": self.call_sid})
        except Exception as exc:
            logger.error("WebSocket error", extra={"error": str(exc)})
        finally:
            self._running = False
            await self._cleanup()

    # ------------------------------------------------------------------
    # Twilio message dispatch
    # ------------------------------------------------------------------

    async def _handle_message(self, raw: str) -> None:
        try:
            msg: dict[str, Any] = json.loads(raw)
        except json.JSONDecodeError:
            return

        event_type = msg.get("event", "")

        if event_type == "connected":
            logger.info("🔗 Stream CONNECTED")

        elif event_type == "start":
            logger.info("▶️  Stream START")
            await self._handle_start(msg)

        elif event_type == "media":
            self._media_packets_received += 1
            if self._media_packets_received == 1:
                logger.info("🎵 First audio packet!")
            elif self._media_packets_received % 150 == 0:
                logger.info("🎵 Audio flowing", extra={"packets": self._media_packets_received})
            await self._handle_media(msg)

        elif event_type == "stop":
            logger.info("⏹️  Stream STOP")
            await self._handle_stop(msg)

        elif event_type == "mark":
            # Twilio sends mark events for synchronisation
            mark_name = msg.get("mark", {}).get("name", "")
            logger.info("🔖 Mark received", extra={"mark": mark_name})
            if mark_name == "tts_done":
                # TTS finished playing – resume listening
                self._is_speaking = False
                logger.info("👂 Resumed listening after TTS")

    async def _handle_start(self, msg: dict[str, Any]) -> None:
        start_data = msg.get("start", {})
        self.call_sid = start_data.get("callSid", "unknown")
        self.stream_sid = msg.get("streamSid", "")

        logger.info("Media stream started", extra={
            "call_sid": self.call_sid,
            "stream_sid": self.stream_sid,
        })

        # Check if this is a RECONNECT for an existing call
        existing_session = await self.call_manager.get_session(self.call_sid)
        is_reconnect = existing_session is not None

        if not is_reconnect:
            custom_params = start_data.get("customParameters", {})
            await self.call_manager.create_session(
                call_sid=self.call_sid,
                caller_number=custom_params.get("caller", ""),
                called_number=custom_params.get("called", ""),
            )
            logger.info("🆕 New call session created")
        else:
            logger.info("🔄 Reconnected to existing call session — conversation continues")

        # Always start a fresh Deepgram connection for this stream
        self._deepgram = DeepgramClient(
            api_key=settings.deepgram_api_key,
            on_transcript=self._on_transcript,
        )
        await self._deepgram.connect()

        if not is_reconnect:
            # Only greet on the first connection, not on reconnects after TTS
            await asyncio.sleep(1.0)
            await self._speak("Hello! How can I help you today?")
        else:
            # On reconnect just resume listening silently
            logger.info("👂 Listening resumed after TTS reconnect")

    async def _handle_media(self, msg: dict[str, Any]) -> None:
        if not self._deepgram:
            return
        # Skip audio while Twilio is playing back TTS
        # (avoids the AI hearing its own voice)
        if self._is_speaking:
            return
        payload = msg.get("media", {}).get("payload", "")
        if payload:
            await self._deepgram.send_audio(base64.b64decode(payload))

    async def _handle_stop(self, msg: dict[str, Any]) -> None:
        if self.call_sid:
            await self.call_manager.update_status(self.call_sid, CallStatus.COMPLETED)

    # ------------------------------------------------------------------
    # Transcript callback
    # ------------------------------------------------------------------

    async def _on_transcript(self, transcript: str, is_final: bool) -> None:
        if not transcript.strip() or not is_final or not self.call_sid:
            return

        if self._is_speaking:
            logger.debug("Ignoring transcript – AI is speaking")
            return

        logger.info("🎤 User said", extra={"transcript": transcript})

        try:
            response = await self.orchestrator.handle_transcript(
                call_sid=self.call_sid,
                transcript=transcript,
            )
            logger.info("🤖 AI response", extra={"text": response.text})
            await self._speak(response.text)

            if response.should_end_call:
                await self._end_call()

        except Exception as exc:
            logger.error("Pipeline error", extra={"error": str(exc)})
            await self._speak("I'm sorry, something went wrong. Please try again.")

    # ------------------------------------------------------------------
    # TTS
    # ------------------------------------------------------------------

    async def _speak(self, text: str) -> None:
        if not self.call_sid:
            return

        logger.info("🔊 Speaking", extra={"text": text[:120]})

        # Set flag BEFORE calling TTS so incoming audio is ignored
        self._is_speaking = True

        success = await self._tts.say(call_sid=self.call_sid, text=text)

        if success:
            logger.info("✅ TTS redirect sent — waiting for reconnect")
            # _is_speaking will be set False when stream reconnects
            # (in _handle_start, is_reconnect=True branch)
        else:
            logger.error("❌ TTS failed — resuming listening anyway")
            self._is_speaking = False

    async def _end_call(self) -> None:
        logger.info("📵 Ending call", extra={"call_sid": self.call_sid})
        if self.call_sid:
            await self.call_manager.update_status(self.call_sid, CallStatus.COMPLETED)

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    async def _cleanup(self) -> None:
        if self._deepgram:
            await self._deepgram.close()
        if self.call_sid:
            # Only end session if call is truly done (not just a TTS reconnect)
            session = await self.call_manager.get_session(self.call_sid)
            if session and session.status == CallStatus.COMPLETED:
                await self.call_manager.end_session(self.call_sid)
        logger.info("🧹 Handler cleaned up", extra={"call_sid": self.call_sid})
