"""All settings come from the environment (backend/.env locally). No secrets live in code."""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

BACKEND_DIR = Path(__file__).resolve().parent.parent

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

# SERP_API_KEY is accepted too because older deploy configs used that name.
SERPAPI_KEY = os.getenv("SERPAPI_KEY") or os.getenv("SERP_API_KEY") or ""
JOB_CACHE_MINUTES = int(os.getenv("JOB_CACHE_MINUTES", "60"))

# Set DATABASE_URL to use PostgreSQL (e.g. a free Neon or Supabase database). Otherwise SQLite at DATABASE_PATH.
DATABASE_URL = os.getenv("DATABASE_URL", "")
DATABASE_PATH = os.getenv("DATABASE_PATH", str(BACKEND_DIR / "data" / "jobsaathi.db"))
SESSION_DAYS = int(os.getenv("SESSION_DAYS", "7"))

# Email (verification codes and password reset). Leave SMTP_HOST empty to switch both off.
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM = os.getenv("SMTP_FROM", "")
EMAIL_CODE_MINUTES = int(os.getenv("EMAIL_CODE_MINUTES", "15"))

# Optional error tracking (sentry.io). Leave empty to switch off.
SENTRY_DSN = os.getenv("SENTRY_DSN", "")

# Read scanned resumes with OCR when the OCR packages are installed (requirements-ocr.txt).
OCR_ENABLED = os.getenv("OCR_ENABLED", "true").lower() in ("1", "true", "yes")

MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "5"))
MAX_RESUME_PAGES = int(os.getenv("MAX_RESUME_PAGES", "10"))
# Longer resume text is cut off here; a real resume is well under this.
MAX_RESUME_CHARS = int(os.getenv("MAX_RESUME_CHARS", "60000"))

# Ceilings on paid calls per day across all users, so abuse cannot run up a bill. 0 means no ceiling.
LLM_DAILY_LIMIT = int(os.getenv("LLM_DAILY_LIMIT", "3000"))
SERPAPI_DAILY_LIMIT = int(os.getenv("SERPAPI_DAILY_LIMIT", "40"))

# A shared secret between the frontend and this backend. When set, every request must carry it,
# so the backend cannot be used directly from the internet.
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")
# The interactive API pages (/docs). Leave off in production.
ENABLE_DOCS = os.getenv("ENABLE_DOCS", "false").lower() in ("1", "true", "yes")

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
CORS_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:8507,http://localhost:5173").split(",") if o.strip()]


def setup_cors(app):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
