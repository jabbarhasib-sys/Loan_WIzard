from __future__ import annotations

import os
import sys
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_PACKAGE_DIR = Path(__file__).resolve().parent
_ENV_FILE = (
    None
    if ("pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ)
    else (".env", "../.env")
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LW_",
        extra="ignore",
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
    )

    environment: str = (
        "test" if ("pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ) else "local"
    )
    database_url: str = "postgresql://loanwizard:loanwizard@localhost:5432/loanwizard"
    redis_url: str = "redis://localhost:6379/0"
    rules_path: Path = _PACKAGE_DIR / "rules" / "policies" / "rules_v1.yaml"

    # LiveKit (video session). Leave unset to run the demo without a video room.
    livekit_url: str | None = None
    livekit_api_key: SecretStr | None = None
    livekit_api_secret: SecretStr | None = None

    # Admin review. Leave unset to disable every /admin route. Minimum 16 characters.
    admin_token: SecretStr | None = None

    # Auth settings (JWT secrets required in production)
    jwt_secret: SecretStr | None = None
    admin_jwt_secret: SecretStr | None = None

    @property
    def video_configured(self) -> bool:
        return bool(self.livekit_url and self.livekit_api_key and self.livekit_api_secret)

    @property
    def auth_configured(self) -> bool:
        return bool(self.jwt_secret and self.admin_jwt_secret)
