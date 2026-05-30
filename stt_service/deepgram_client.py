"""
Deepgram Streaming STT Client - with full debug logging.
"""

import asyncio
import json
from typing import Awaitable, Callable, Optional

import websockets
from websockets.exceptions import ConnectionClosed

from shared.logger import get_logger

logger = get_logger(__name__)

DEEPGRAM_WS_URL = (
    "wss://api.deepgram.com/v1/listen"
    "?model={model}"
    "&encoding=mulaw"
    "&sample_rate=8000"
    "&channels=1"
    "&punctuate=true"
    "&interim_results=true"
    "&utterance_end_ms=1000"
    "&vad_events=true"
    "&endpointing=300"
)

TranscriptCallback = Callable[[str, bool], Awaitable[None]]


class DeepgramClient:
    def __init__(
        self,
        api_key: str,
        on_transcript: TranscriptCallback,
        model: str = "nova-2",
    ) -> None:
        self._api_key = api_key
        self._on_transcript = on_transcript
        self._model = model
        self._ws = None
        self._receiver_task: Optional[asyncio.Task] = None
        self._connected = False
        self._audio_chunks_sent = 0

    async def connect(self) -> None:
        url = DEEPGRAM_WS_URL.format(model=self._model)
        headers = {"Authorization": f"Token {self._api_key}"}

        logger.info("Connecting to Deepgram", extra={"model": self._model, "url": url})

        try:
            self._ws = await websockets.connect(
                url,
                extra_headers=headers,
                ping_interval=10,
                ping_timeout=20,
            )
            self._connected = True
            logger.info("✅ Connected to Deepgram successfully")
            self._receiver_task = asyncio.create_task(self._receive_loop())
        except Exception as exc:
            logger.error("❌ Failed to connect to Deepgram", extra={"error": str(exc)})
            raise

    async def close(self) -> None:
        self._connected = False
        logger.info(
            "Closing Deepgram connection",
            extra={"audio_chunks_sent": self._audio_chunks_sent},
        )

        if self._receiver_task and not self._receiver_task.done():
            self._receiver_task.cancel()
            try:
                await self._receiver_task
            except asyncio.CancelledError:
                pass

        if self._ws:
            try:
                await self._ws.send(json.dumps({"type": "CloseStream"}))
                await self._ws.close()
            except Exception:
                pass

        logger.info("Deepgram connection closed")

    async def send_audio(self, audio_bytes: bytes) -> None:
        if not self._connected or not self._ws:
            return
        try:
            await self._ws.send(audio_bytes)
            self._audio_chunks_sent += 1

            # Log every 50 chunks so we know audio is flowing
            if self._audio_chunks_sent % 50 == 0:
                logger.info(
                    "🎤 Audio flowing to Deepgram",
                    extra={"chunks_sent": self._audio_chunks_sent},
                )
        except ConnectionClosed:
            logger.warning("Deepgram connection closed while sending audio")
            self._connected = False
        except Exception as exc:
            logger.error("Error sending audio to Deepgram", extra={"error": str(exc)})

    async def _receive_loop(self) -> None:
        if not self._ws:
            return

        logger.info("Deepgram receiver loop started")
        messages_received = 0

        try:
            async for raw_message in self._ws:
                messages_received += 1
                if messages_received == 1:
                    logger.info("📨 First message received from Deepgram")

                if not isinstance(raw_message, str):
                    logger.debug("Non-text message from Deepgram (binary keepalive)")
                    continue

                await self._process_message(raw_message)

        except ConnectionClosed as exc:
            logger.warning(
                "Deepgram WebSocket closed",
                extra={"messages_received": messages_received, "reason": str(exc)},
            )
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.error(
                "Deepgram receiver loop error",
                extra={"error": str(exc), "messages_received": messages_received},
            )
        finally:
            self._connected = False
            logger.info(
                "Deepgram receiver loop ended",
                extra={"total_messages": messages_received},
            )

    async def _process_message(self, raw: str) -> None:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Non-JSON from Deepgram", extra={"raw": raw[:100]})
            return

        msg_type = data.get("type", "unknown")

        # Log ALL message types so we can see what Deepgram is sending
        logger.info("📩 Deepgram message", extra={"type": msg_type})

        if msg_type == "Results":
            channel = data.get("channel", {})
            alternatives = channel.get("alternatives", [])

            if not alternatives:
                logger.debug("Results with no alternatives")
                return

            transcript: str = alternatives[0].get("transcript", "").strip()
            confidence: float = alternatives[0].get("confidence", 0.0)
            is_final: bool = data.get("is_final", False)
            speech_final: bool = data.get("speech_final", False)

            logger.info(
                "📝 Transcript result",
                extra={
                    "transcript": transcript,
                    "confidence": confidence,
                    "is_final": is_final,
                    "speech_final": speech_final,
                },
            )

            if not transcript:
                logger.debug("Empty transcript received")
                return

            await self._on_transcript(transcript, is_final or speech_final)

        elif msg_type == "Metadata":
            logger.info("Deepgram metadata", extra={"metadata": str(data)[:200]})

        elif msg_type == "SpeechStarted":
            logger.info("🗣️ Speech detected by Deepgram VAD")

        elif msg_type == "UtteranceEnd":
            logger.info("🔇 Utterance ended (silence detected)")

        elif msg_type == "Error":
            logger.error("❌ Deepgram error event", extra={"data": data})

        else:
            logger.info("Unknown Deepgram message type", extra={"type": msg_type, "data": str(data)[:200]})
