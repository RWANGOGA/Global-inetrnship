"""Groq voice adapter — speech-to-text (Whisper) and English text-to-speech.

Replaces the old DeepL voice adapter, which called /v2/tts and /v2/stt
endpoints DeepL does not have (DeepL's speech product is a paid real-time
WebSocket API, and DeepL has no plain text-to-speech). DeepL is still used
for translation (``translation.py``).

Raises ``VoiceNotConfigured`` before any network call when GROQ_API_KEY is
missing, so callers can fall back (typed answers, the browser's own voice).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.application.ports import VoiceClient
from app.core.config import Settings, get_settings
from app.core.errors import VoiceNotConfigured


@dataclass
class VoiceOptions:
    lang: str = "en"
    voice: str = ""
    speed: float = 1.0


class GroqVoiceClient(VoiceClient):
    def __init__(self, settings: Optional[Settings] = None) -> None:
        s = settings or get_settings()
        self._stt_model = s.groq_stt_model
        self._tts_model = s.groq_tts_model
        self._voice = s.groq_tts_voice
        self._client = None
        if s.groq_api_key:
            from groq import Groq

            self._client = Groq(api_key=s.groq_api_key)

    def _need(self):
        if self._client is None:
            raise VoiceNotConfigured("Voice is not configured. Set GROQ_API_KEY in backend/.env.local.")
        return self._client

    def transcribe(self, audio: bytes, filename: str = "answer.webm", lang: str = "en") -> str:
        result = self._need().audio.transcriptions.create(
            file=(filename, audio), model=self._stt_model, language=lang, response_format="json",
        )
        return (getattr(result, "text", "") or "").strip()

    def speak(self, text: str, voice: str = "") -> bytes:
        response = self._need().audio.speech.create(
            model=self._tts_model, voice=voice or self._voice, input=text[:4000], response_format="wav",
        )
        return response.read()

    async def text_to_speech(self, text: str, options: Optional[VoiceOptions] = None) -> bytes:
        return self.speak(text, (options.voice if options else ""))

    async def speech_to_text(self, audio_data: bytes, options: Optional[VoiceOptions] = None) -> str:
        return self.transcribe(audio_data, lang=(options.lang if options else "en"))

    async def close(self) -> None:
        return None
