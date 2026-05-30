"""
Outbound Call Service – dials a phone number using Twilio REST API.

The called person picks up → Twilio hits /outbound-call-answered webhook
→ Media Stream opens → same AI pipeline runs as inbound calls.
"""

from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

from voice_gateway.config import get_settings
from shared.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


class OutboundCaller:
    """
    Places outbound calls via Twilio REST API.
    """

    def __init__(self) -> None:
        self._client = Client(
            settings.twilio_account_sid,
            settings.twilio_auth_token,
        )

    async def call(
        self,
        to_number: str,
        from_number: str = "",
        greeting: str = "Hello! This is your AI assistant. How can I help you today?",
    ) -> dict:
        """
        Dial a phone number and connect it to the AI pipeline.

        Args:
            to_number:   Number to call in E.164 format e.g. +14155552671
            from_number: Your Twilio number. Defaults to TWILIO_PHONE_NUMBER in .env
            greeting:    First thing the AI says when the call is answered.

        Returns:
            dict with call_sid and status.
        """
        from_number = from_number or settings.twilio_phone_number

        # Build the webhook URL Twilio will hit when the call is answered
        answered_url = f"{settings.public_base_url}/outbound-call-answered"
        # Pass greeting as a query param so the handler can use it
        import urllib.parse
        answered_url += "?greeting=" + urllib.parse.quote(greeting)

        status_callback = f"{settings.public_base_url}/call-status"

        logger.info(
            "Placing outbound call",
            extra={"to": to_number, "from": from_number},
        )

        try:
            import asyncio
            loop = asyncio.get_event_loop()
            call = await loop.run_in_executor(
                None,
                lambda: self._client.calls.create(
                    to=to_number,
                    from_=from_number,
                    url=answered_url,
                    status_callback=status_callback,
                    status_callback_method="POST",
                ),
            )

            logger.info(
                "Outbound call placed",
                extra={"call_sid": call.sid, "status": call.status},
            )

            return {
                "success": True,
                "call_sid": call.sid,
                "status": call.status,
                "to": to_number,
                "from": from_number,
            }

        except TwilioRestException as exc:
            logger.error(
                "Failed to place outbound call",
                extra={"to": to_number, "error": str(exc)},
            )
            return {
                "success": False,
                "error": str(exc),
                "to": to_number,
            }
