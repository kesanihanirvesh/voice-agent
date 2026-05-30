"""
Transcription Handler – post-processing layer for raw Deepgram transcripts.

Provides:
  - Deduplication of identical consecutive transcripts.
  - Minimum confidence filtering.
  - Utterance buffering: accumulates interim results until a final fires.
"""

import asyncio
from typing import Awaitable, Callable, Optional

from shared.logger import get_logger
from shared.models import TranscriptEvent, TranscriptType

logger = get_logger(__name__)

FinalTranscriptCallback = Callable[[TranscriptEvent], Awaitable[None]]


class TranscriptionHandler:
    """
    Sits between the raw Deepgram callback and the orchestrator.

    Args:
        call_sid: Twilio CallSid used for logging and event tagging.
        on_final_transcript: Async callback invoked only for final utterances.
        min_confidence: Discard transcripts below this threshold (0–1).
    """

    def __init__(
        self,
        call_sid: str,
        on_final_transcript: FinalTranscriptCallback,
        min_confidence: float = 0.5,
    ) -> None:
        self._call_sid = call_sid
        self._on_final = on_final_transcript
        self._min_confidence = min_confidence

        # Buffer for the current utterance interim text
        self._current_interim: str = ""
        # Last fired final text – used for deduplication
        self._last_final: str = ""

    async def handle_transcript(self, text: str, is_final: bool, confidence: float = 1.0) -> None:
        """
        Process a transcript event from Deepgram.

        Args:
            text: Transcript text.
            is_final: Whether this is a final (non-revisable) transcript.
            confidence: Confidence score (0–1).
        """
        text = text.strip()
        if not text:
            return

        if not is_final:
            # Just track interim for potential UI display
            self._current_interim = text
            logger.debug(
                "Interim transcript",
                extra={"call_sid": self._call_sid, "text": text},
            )
            return

        # ---- Final transcript ------------------------------------------
        # Skip low-confidence results
        if confidence < self._min_confidence:
            logger.debug(
                "Transcript below confidence threshold",
                extra={"confidence": confidence, "text": text},
            )
            return

        # Deduplicate: skip if identical to last final
        if text == self._last_final:
            logger.debug("Duplicate transcript skipped", extra={"text": text})
            return

        self._last_final = text
        self._current_interim = ""

        event = TranscriptEvent(
            call_sid=self._call_sid,
            text=text,
            transcript_type=TranscriptType.FINAL,
            confidence=confidence,
            is_final=True,
        )

        logger.info(
            "Final transcript ready",
            extra={"call_sid": self._call_sid, "text": text},
        )
        await self._on_final(event)
