"""Application configuration settings for MachIntel backend."""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "MachIntel Predictive Maintenance API"
    app_version: str = "1.0.0"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"

    db_path: Path = PROJECT_ROOT / "backend" / "machintel.db"
    model_path: Path = PROJECT_ROOT / "ml" / "artifacts" / "machintel_model_v1.joblib"
    metadata_path: Path = PROJECT_ROOT / "ml" / "artifacts" / "model_metadata_v1.json"
    dashboard_dir: Path = PROJECT_ROOT / "dashboard"

    cors_origins: str = "http://127.0.0.1:8000,http://localhost:8000"
    max_upload_bytes: int = 5 * 1024 * 1024
    max_batch_size: int = 2000

    model_config = SettingsConfigDict(
        env_prefix="MACHINTEL_",
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def sqlite_url(self) -> str:
        resolved = self.db_path if self.db_path.is_absolute() else (PROJECT_ROOT / self.db_path)
        return f"sqlite:///{resolved.as_posix()}"


settings = Settings()
