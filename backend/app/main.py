import hmac
import logging
import re
import threading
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


DATABASE_RETRY_SECONDS = 20
_database = {"ready": False, "tried_at": 0.0}
_database_lock = threading.Lock()


def _explain(error: Exception) -> str:
    """Why the database could not be reached, in plain words, with any password removed."""
    text = re.sub(r"//[^@/\s]+@", "//***@", str(error))[:400]
    low = text.lower()
    if "authentication failed" in low or "bad auth" in low or "password authentication" in low:
        hint = "The user name or password in DATABASE_URL is wrong."
    elif "dns" in low or "name or service not known" in low or "getaddrinfo" in low or "could not translate host" in low:
        hint = "The host name in DATABASE_URL does not exist. Copy the address again from your database provider."
    elif "timed out" in low or "timeout" in low or "serverselection" in type(error).__name__.lower():
        hint = ("The database did not answer. For MongoDB Atlas, open Network Access and allow 0.0.0.0/0; "
                "also check the cluster is not paused.")
    elif "invalid uri" in low or "must be escaped" in low or "invalid" in low:
        hint = ("DATABASE_URL is not a valid address. Remove quotes and spaces, and if the password has symbols "
                "like @ # / : use one made of letters and numbers.")
    else:
        hint = "Check DATABASE_URL."
    return f"{hint} ({type(error).__name__}: {text})"


def database_ready() -> bool:
    """Set the database up on first use. After a failure, try again only every few seconds."""
    if _database["ready"]:
        return True
    with _database_lock:
        if _database["ready"]:
            return True
        if time.time() - _database["tried_at"] < DATABASE_RETRY_SECONDS:
            return False
        _database["tried_at"] = time.time()
        try:
            database.init_db()
            _database["ready"] = True
            logger.info("Database connected (%s).", database.kind())
        except Exception as error:
            logger.error("DATABASE NOT REACHABLE. The site stays up but nobody can sign in. %s", _explain(error))
        return _database["ready"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    # A database problem must not stop the server: the site would vanish behind a 502 with no explanation.
    database_ready()
    if not config.GROQ_API_KEY:
        logger.warning("GROQ_API_KEY is not set: reviews, the advisor and AI writing are disabled.")
    if not config.SERPAPI_KEY:
        logger.warning("SERPAPI_KEY is not set: no internships will be fetched.")
    if not mailer.enabled():
        logger.warning("SMTP is not configured: email verification and password reset are off.")
    if not config.INTERNAL_API_KEY:
        logger.warning("INTERNAL_API_KEY is not set: anyone who can reach this backend can call it directly.")
    logger.info("Job Saathi backend ready (database: %s, AI: %s, jobs: %s, email: %s, OCR: %s, docs: %s)",
                database.kind() if config.DATABASE_URL else config.DATABASE_PATH,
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
    if request.url.path not in OPEN_PATHS and request.method != "OPTIONS" and not database_ready():
        return JSONResponse(status_code=503, content={
            "detail": "Job Saathi cannot reach its database right now. Try again in a minute."})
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
        database_ok = database_ready()
        if database_ok:
            database.ping()
    except Exception:
        database_ok = False
    body = {"status": "ok" if database_ok else "degraded", "database": database_ok}
    # Always 200: a database outage should show a message on the site, not make the host restart it in a loop.
    return JSONResponse(status_code=200, content=body)
