"""
Twilio HTTP webhook routes.
"""

import urllib.parse

from fastapi import APIRouter, Form, Request
from fastapi.responses import Response
from pydantic import BaseModel

from voice_gateway.config import get_settings
from shared.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()

router = APIRouter()


class OutboundCallRequest(BaseModel):
    to: str
    from_number: str = ""
    greeting: str = "Hello! This is your AI assistant. How can I help you today?"


@router.get("/health")
async def health_check() -> dict:
    return {"status": "ok", "service": "voice-ai-gateway"}


@router.post("/incoming-call")
async def incoming_call(
    request: Request,
    CallSid: str = Form(...),
    From: str = Form(default=""),
    To: str = Form(default=""),
) -> Response:
    """
    Entry point for inbound calls.
    Opens Media Stream immediately — greeting is sent from WebSocket handler.
    """
    logger.info("📞 Incoming call", extra={"call_sid": CallSid, "from": From, "to": To})

    ws_base = settings.public_base_url.replace("https://", "wss://").replace("http://", "ws://")
    stream_url = f"{ws_base}/audio-stream"

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{stream_url}">
            <Parameter name="caller" value="{From}"/>
            <Parameter name="called" value="{To}"/>
        </Stream>
    </Connect>
</Response>"""

    return Response(content=twiml, media_type="text/xml")


@router.post("/twiml-say")
async def twiml_say(request: Request) -> Response:
    """
    Speaks text via <Say> then reconnects the Media Stream.

    Called by TwilioTTS when the AI needs to respond.
    After <Say> finishes, <Connect><Stream> reopens the WebSocket
    so the conversation continues.

    The WebSocket handler detects this as a reconnect (existing session)
    and resumes listening without playing the greeting again.
    """
    query_params = dict(request.query_params)
    text = query_params.get("text", "")
    voice = query_params.get("voice", "Polly.Joanna")
    call_sid = query_params.get("call_sid", "")

    ws_base = settings.public_base_url.replace("https://", "wss://").replace("http://", "ws://")
    stream_url = f"{ws_base}/audio-stream"

    safe_text = (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
    )

    logger.info("🗣️ TwiML Say", extra={"call_sid": call_sid, "text": text[:80]})

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="{voice}">{safe_text}</Say>
    <Connect>
        <Stream url="{stream_url}"/>
    </Connect>
</Response>"""

    return Response(content=twiml, media_type="text/xml")


@router.post("/outbound-call-answered")
async def outbound_call_answered(
    request: Request,
    CallSid: str = Form(...),
    To: str = Form(default=""),
    From: str = Form(default=""),
) -> Response:
    """Twilio webhook when outbound call is answered."""
    logger.info("📲 Outbound call answered", extra={"call_sid": CallSid})

    ws_base = settings.public_base_url.replace("https://", "wss://").replace("http://", "ws://")
    stream_url = f"{ws_base}/audio-stream"

    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{stream_url}">
            <Parameter name="caller" value="{To}"/>
            <Parameter name="called" value="{From}"/>
        </Stream>
    </Connect>
</Response>"""

    return Response(content=twiml, media_type="text/xml")


@router.post("/make-call")
async def make_call(body: OutboundCallRequest) -> dict:
    """Trigger an outbound call."""
    from voice_gateway.outbound_caller import OutboundCaller
    caller = OutboundCaller()
    result = await caller.call(
        to_number=body.to,
        from_number=body.from_number,
        greeting=body.greeting,
    )
    return result


@router.post("/call-status")
async def call_status(
    CallSid: str = Form(...),
    CallStatus: str = Form(default=""),
) -> dict:
    logger.info("📋 Call status", extra={"call_sid": CallSid, "status": CallStatus})
    return {"received": True}
