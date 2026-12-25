import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

JWT_SECRET = os.getenv("JWT_SECRET", "")
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
]
DATABASE_URL = os.getenv("DATABASE_URL") or (
    f"sqlite:///{(Path(__file__).resolve().parent / 'leave_management.db').as_posix()}"
)
BUSINESS_TIMEZONE = os.getenv("BUSINESS_TIMEZONE", "Asia/Kolkata")
SESSION_COOKIE_NAME = os.getenv("SESSION_COOKIE_NAME", "leave_session")
CSRF_COOKIE_NAME = os.getenv("CSRF_COOKIE_NAME", "leave_csrf")
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_TIMEOUT_SECONDS = float(os.getenv("OLLAMA_TIMEOUT_SECONDS", "60"))
DOCUMENT_STORAGE_DIR = Path(
    os.getenv(
        "DOCUMENT_STORAGE_DIR",
        str(Path(__file__).resolve().parent / "private_documents"),
    )
).resolve()
MAX_DOCUMENT_SIZE_BYTES = int(os.getenv("MAX_DOCUMENT_SIZE_BYTES", str(10 * 1024 * 1024)))


def validate_settings() -> None:
    if not JWT_SECRET or JWT_SECRET == "replace-with-a-random-secret-before-running":
        raise RuntimeError(
            "Set JWT_SECRET in the environment or project .env file before starting the API."
        )
    if JWT_EXPIRE_MINUTES < 1:
        raise RuntimeError("JWT_EXPIRE_MINUTES must be a positive integer.")
    if OLLAMA_TIMEOUT_SECONDS <= 0:
        raise RuntimeError("OLLAMA_TIMEOUT_SECONDS must be a positive number.")
