"""
Twilio TTS – redirects call to /twiml-say which speaks text
then reconnects the Media Stream.
"""

import asyncio
import urllib.parse

from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

from voice_gateway.config import get_settings
from shared.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


class TwilioTTS:

    def __init__(self, account_sid: str, auth_token: str) -> None:
        self._client = Client(account_sid, auth_token)

    async def say(self, call_sid: str, text: str, voice: str = "Polly.Joanna") -> bool:
        """
        Speak text into a live call.

        Redirects the call to /twiml-say?text=...&call_sid=...
        Twilio fetches that URL, speaks the text via <Say>,
        then reconnects the Media Stream WebSocket.
        """
        params = urllib.parse.urlencode({
            "text": text,
            "voice": voice,
            "call_sid": call_sid,
        })
        twiml_url = f"{settings.public_base_url}/twiml-say?{params}"

        logger.info(
            "🔀 Redirecting call for TTS",
            extra={"call_sid": call_sid, "text": text[:80]},
        )

        try:
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self._client.calls(call_sid).update(
                    url=twiml_url,
                    method="POST",
                ),
            )
            logger.info("✅ TTS redirect sent", extra={"call_sid": call_sid})
            return True

        except TwilioRestException as exc:
            logger.error(
                "❌ Twilio TTS error",
                extra={
                    "call_sid": call_sid,
                    "error": str(exc),
                    "status": exc.status,
                    "code": exc.code,
                },
            )
            return False

        except Exception as exc:
            logger.error("❌ TTS error", extra={"call_sid": call_sid, "error": str(exc)})
            return False
