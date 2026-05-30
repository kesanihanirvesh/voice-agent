"""
Voice Gateway – FastAPI application entry point.

Mounts:
  • HTTP routes  (twilio_routes.py)
  • WebSocket endpoint  /audio-stream

Application lifecycle:
  • on_startup  – initialise shared services (CallManager, Orchestrator)
  • on_shutdown – clean up open connections
"""

import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket

from voice_gateway.config import get_settings
from voice_gateway.twilio_routes import router as twilio_router
from voice_gateway.call_manager import CallManager
from voice_gateway.websocket_handler import WebSocketHandler
from agent_orchestrator.orchestrator import AgentOrchestrator
from shared.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


# ---------------------------------------------------------------------------
# Application lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialise and teardown shared resources."""
    logger.info("Voice AI Gateway starting up")

    # Shared singletons attached to app.state so routes can access them
    app.state.call_manager = CallManager()
    app.state.orchestrator = AgentOrchestrator(call_manager=app.state.call_manager)

    logger.info(
        "Services initialised",
        extra={
            "llm_provider": settings.default_llm_provider,
            "public_url": settings.public_base_url,
        },
    )
    yield
    # ---- Shutdown ----
    logger.info("Voice AI Gateway shutting down")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Voice AI Gateway",
    description="Real-time AI voice calling system powered by Twilio + Deepgram + LLM",
    version="1.0.0",
    lifespan=lifespan,
)

# Mount Twilio HTTP webhooks
app.include_router(twilio_router)


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/audio-stream")
async def audio_stream(websocket: WebSocket) -> None:
    """
    Twilio Media Stream WebSocket endpoint.

    One WebSocket connection per active call.
    The handler runs until the call ends or the connection drops.
    """
    handler = WebSocketHandler(
        websocket=websocket,
        call_manager=app.state.call_manager,
        orchestrator=app.state.orchestrator,
    )
    await handler.run()


# ---------------------------------------------------------------------------
# Dev server entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    uvicorn.run(
        "voice_gateway.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower(),
    )
