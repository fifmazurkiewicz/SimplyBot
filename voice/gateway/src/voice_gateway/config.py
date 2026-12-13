"""Konfiguracja gateway ze zmiennych `VOICE_GATEWAY_*` (lista w `.env.example`)."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VOICE_GATEWAY_", env_file=".env", extra="ignore", populate_by_name=True
    )

    service_token: SecretStr = Field(default=SecretStr(""), repr=False)
    bot_core_url: str = "http://127.0.0.1:8080"
    # Sesja jest w cookie, więc handshake WS musi pochodzić z zaufanego originu
    # (ochrona przed cross-site WebSocket hijacking). Domyślnie: dev UI (Vite).
    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://127.0.0.1:5173", "http://localhost:5173"]
    )
    stt_backend: str = "stub"
    tts_backend: str = "stub"
    elevenlabs_api_key: SecretStr = Field(default=SecretStr(""), repr=False)
    elevenlabs_voice_id: str = ""
    speech_timeout_s: float = Field(default=30.0, gt=0, allow_inf_nan=False)
    # Limity nadużyć: ramka audio, jedna wypowiedź, długość rozmowy.
    max_frame_bytes: int = Field(default=64 * 1024, gt=0)
    max_utterance_bytes: int = Field(default=2 * 1024 * 1024, gt=0)
    max_utterances_per_session: int = Field(default=200, gt=0)
    # Cała rozmowa głosowa (od `ready`); po limicie: dokończ bieżące zdanie → pożegnanie → close.
    # Ostatnie ~10 s przed limitem nic nie przerywamy — egzekucja dopiero po upływie.
    max_call_s: float = Field(default=180.0, gt=0, allow_inf_nan=False)
    # Limit minął w trakcie odpowiedzi bota: dokończ ją (do tylu sekund), potem pożegnanie.
    call_grace_s: float = Field(default=20.0, ge=0, allow_inf_nan=False)
    bot_core_timeout_s: float = Field(default=30.0, gt=0, allow_inf_nan=False)
    # VA-05 / D-96: domyślnie VAD w gateway; `signal` = opcjonalny end_of_speech z UI.
    utterance_end: str = "vad"
    vad_silence_ms: int = Field(default=600, ge=100, le=5000)
    vad_energy_threshold: int = Field(default=400, ge=0)
    barge_min_bytes: int = Field(default=1, ge=1)
    max_recording_bytes: int = Field(default=8 * 1024 * 1024, gt=0)
