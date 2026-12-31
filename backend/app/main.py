import hmac
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import config
from app.config import setup_cors
from app.routes import auth, chat, generate, recommend, resume
from app.services import database, mailer, resume_parser

logging.basicConfig(level=config.LOG_LEVEL, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("jobsaathi")

if config.SENTRY_DSN:
    try:
        import sentry_sdk
        # send_default_pii stays off so resumes, emails and tokens are not sent to Sentry.
        # No local variables or request bodies either: those can hold passwords and resume text.
        sentry_sdk.init(dsn=config.SENTRY_DSN, traces_sample_rate=0.0, send_default_pii=False,
                        include_local_variables=False, max_request_body_size="never")
        logger.info("Error tracking is on.")
    except ImportError:
        logger.warning("SENTRY_DSN is set but sentry-sdk is not installed.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    if not config.GROQ_API_KEY:
        logger.warning("GROQ_API_KEY is not set: reviews, the advisor and AI writing are disabled.")
    if not config.SERPAPI_KEY:
        logger.warning("SERPAPI_KEY is not set: no internships will be fetched.")
    if not mailer.enabled():
        logger.warning("SMTP is not configured: email verification and password reset are off.")
    if not config.INTERNAL_API_KEY:
        logger.warning("INTERNAL_API_KEY is not set: anyone who can reach this backend can call it directly.")
    logger.info("Job Saathi backend ready (database: %s, AI: %s, jobs: %s, email: %s, OCR: %s, docs: %s)",
                "PostgreSQL" if database.is_postgres() else config.DATABASE_PATH,
                "on" if config.GROQ_API_KEY else "off", "on" if config.SERPAPI_KEY else "off",
                "on" if mailer.enabled() else "off", "on" if resume_parser.ocr_available() else "off",
                "on" if config.ENABLE_DOCS else "off")
    yield


docs = {} if config.ENABLE_DOCS else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="Job Saathi Backend", lifespan=lifespan, **docs)
setup_cors(app)

MAX_BODY_BYTES = (config.MAX_UPLOAD_MB + 1) * 1024 * 1024
OPEN_PATHS = {"/", "/health"}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


def _refusal(request: Request):
    """A response for requests that must not reach a route, or None."""
    if request.method in ("POST", "PUT", "PATCH"):
        length = request.headers.get("content-length")
        if length is None:
            return JSONResponse(status_code=411, content={"detail": "Content-Length is required."})
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return JSONResponse(status_code=413, content={"detail": f"This is larger than {config.MAX_UPLOAD_MB} MB."})
    if config.INTERNAL_API_KEY and request.url.path not in OPEN_PATHS and request.method != "OPTIONS":
        if not hmac.compare_digest(request.headers.get("x-internal-key", ""), config.INTERNAL_API_KEY):
            return JSONResponse(status_code=403, content={"detail": "This service only accepts calls from the Job Saathi site."})
    return None


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """One log line per request, and a clean JSON error for anything unexpected."""
    request_id = uuid.uuid4().hex[:8]
    started = time.time()
    try:
        response = _refusal(request) or await call_next(request)
    except Exception as error:
        logger.exception("[%s] %s %s failed", request_id, request.method, request.url.path)
        if config.SENTRY_DSN:
            try:
                import sentry_sdk
                sentry_sdk.capture_exception(error)
            except ImportError:
                pass
        return JSONResponse(
            status_code=500,
            content={"detail": f"Something went wrong on our side. Reference: {request_id}"},
        )
    if config.ENABLE_DOCS and request.url.path in ("/docs", "/redoc"):
        pass  # the docs pages load scripts, which the strict policy below would block
    else:
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
    if request.url.path != "/health":
        logger.info("[%s] %s %s -> %s in %.0f ms", request_id, request.method, request.url.path,
                    response.status_code, (time.time() - started) * 1000)
    return response


app.include_router(auth.router)
app.include_router(resume.router)
app.include_router(recommend.router)
app.include_router(chat.router)
app.include_router(generate.router)


@app.get("/")
def root():
    return {"message": "Job Saathi backend is running"}


@app.get("/health")
def health():
    """For uptime checks. Says nothing about how the server is set up; the startup log has that."""
    try:
        with database.connect() as db:
            db.execute("SELECT 1")
        database_ok = True
    except Exception:
        database_ok = False
    body = {"status": "ok" if database_ok else "degraded", "database": database_ok}
    return JSONResponse(status_code=200 if database_ok else 503, content=body)
