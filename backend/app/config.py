import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "postgresql://modelpilot@localhost:5432/modelpilot")
    anthropic_api_key: str | None = os.getenv("ANTHROPIC_API_KEY") or None
    groq_api_key: str | None = os.getenv("GROQ_API_KEY") or None
    cors_origins: tuple[str, ...] = tuple(
        os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","))
    sql_dir: Path = PROJECT_ROOT / "database"


settings = Settings()
