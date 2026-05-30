"""
Audio Processor – low-level audio helpers.

Twilio sends audio as:
  - Encoding: mulaw (G.711 u-law)
  - Sample rate: 8000 Hz
  - Channels: 1 (mono)
  - Bit depth: 8-bit per sample
  - Payload: base64-encoded binary in the Twilio Media Stream JSON message

This module provides utilities for validating and transforming audio payloads
before forwarding to Deepgram.  All functions are pure (no I/O).
"""

import audioop
import base64
from typing import Optional


def decode_twilio_payload(payload: str) -> Optional[bytes]:
    """
    Decode a base64 Twilio media payload into raw bytes.

    Returns None if the payload is empty or base64 decode fails.
    """
    if not payload:
        return None
    try:
        return base64.b64decode(payload)
    except Exception:
        return None


def mulaw_to_pcm16(mulaw_bytes: bytes) -> bytes:
    """
    Convert 8-bit mulaw (u-law) audio to 16-bit linear PCM.

    Useful for downstream services that require PCM rather than mulaw.
    Deepgram natively accepts mulaw so this is only needed if you add
    a PCM-only TTS or audio processing step.
    """
    return audioop.ulaw2lin(mulaw_bytes, 2)


def calculate_audio_energy(mulaw_bytes: bytes) -> float:
    """
    Calculate the RMS energy of a mulaw audio chunk.

    Returns a float in [0, 1] range (normalised).
    Can be used for basic silence detection before sending to Deepgram.
    """
    if not mulaw_bytes:
        return 0.0
    pcm = mulaw_to_pcm16(mulaw_bytes)
    try:
        rms = audioop.rms(pcm, 2)  # 2 bytes per sample (16-bit)
        # Max RMS for 16-bit audio is 32768
        return min(rms / 32768.0, 1.0)
    except audioop.error:
        return 0.0


def is_silent(mulaw_bytes: bytes, threshold: float = 0.01) -> bool:
    """
    Return True if the audio chunk is below the silence threshold.

    Can be used to avoid sending silent packets to Deepgram.
    """
    return calculate_audio_energy(mulaw_bytes) < threshold
