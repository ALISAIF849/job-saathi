"""Storage for users, sign-in sessions, email codes and resumes.

DATABASE_URL decides where data lives:
- postgresql://...            PostgreSQL
- mongodb://... or mongodb+srv://...   MongoDB (handled by mongo_store.py, see the end of this file)
- empty                       a local SQLite file at DATABASE_PATH
The SQL below runs on both PostgreSQL and SQLite.
"""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Dict, List, Optional

from app import config

TABLES = [
    """CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        email_verified INTEGER NOT NULL DEFAULT 0,
        consent_at TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS email_codes (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        purpose TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        expires_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS resumes (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        file_name TEXT NOT NULL,
        raw_text TEXT NOT NULL,
        page_count INTEGER NOT NULL,
        scanned INTEGER NOT NULL DEFAULT 0,
        ats_score INTEGER,
        review_json TEXT,
        structured_json TEXT,
        created_at TEXT NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_resumes_user ON resumes(user_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_codes_user ON email_codes(user_id, purpose)",
]

# Columns added after the first release: (table, column, definition)
ADDED_COLUMNS = [
    ("users", "email_verified", "INTEGER NOT NULL DEFAULT 1"),  # accounts that predate verification stay usable
    ("resumes", "scanned", "INTEGER NOT NULL DEFAULT 0"),
]


def is_mongo() -> bool:
    return config.DATABASE_URL.lower().startswith(("mongodb://", "mongodb+srv://"))


def is_postgres() -> bool:
    return bool(config.DATABASE_URL) and not is_mongo()


def kind() -> str:
    return "MongoDB" if is_mongo() else "PostgreSQL" if is_postgres() else "SQLite"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class _Connection:
    """Gives SQLite and PostgreSQL the same small interface: '?' placeholders, dict rows."""

    def __init__(self, raw, postgres: bool):
        self.raw = raw
        self.postgres = postgres

    def execute(self, sql: str, params=()):
        if self.postgres:
            sql = sql.replace("?", "%s")
        return self.raw.execute(sql, params)

    def one(self, sql: str, params=()) -> Optional[Dict]:
        row = self.execute(sql, params).fetchone()
        return dict(row) if row else None

    def all(self, sql: str, params=()) -> List[Dict]:
        return [dict(row) for row in self.execute(sql, params).fetchall()]


@contextmanager
def connect():
    if is_postgres():
        import psycopg
        from psycopg.rows import dict_row
        raw = psycopg.connect(config.DATABASE_URL, row_factory=dict_row, connect_timeout=10)
    else:
        raw = sqlite3.connect(config.DATABASE_PATH, timeout=10)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA foreign_keys = ON")
    try:
        yield _Connection(raw, is_postgres())
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()


def init_db():
    if not is_postgres():
        folder = os.path.dirname(config.DATABASE_PATH)
        if folder:
            os.makedirs(folder, exist_ok=True)
    with connect() as db:
        if not is_postgres():
            db.execute("PRAGMA journal_mode = WAL")
        for statement in TABLES:
            db.execute(statement)
    for table, column, definition in ADDED_COLUMNS:
        if is_postgres():
            with connect() as db:
                db.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {definition}")
        else:
            with connect() as db:
                existing = {row["name"] for row in db.all(f"PRAGMA table_info({table})")}
                if column not in existing:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def ping():
    """Raises if the database cannot be reached."""
    with connect() as db:
        db.execute("SELECT 1")


def count(table: str) -> int:
    assert table in ("users", "sessions", "email_codes", "resumes")
    with connect() as db:
        return db.one(f"SELECT COUNT(*) AS n FROM {table}")["n"]


def clear_all():
    """Empty every table (tests only)."""
    with connect() as db:
        db.execute("DELETE FROM users")  # sessions, codes and resumes go with their user


# ---------- Users ----------
USER_FIELDS = "id, name, email, email_verified, created_at"


def create_user(name: str, email: str, password_hash: str, verified: bool) -> Dict:
    user = {"id": str(uuid.uuid4()), "name": name, "email": email, "email_verified": int(verified), "created_at": now()}
    with connect() as db:
        db.execute(
            "INSERT INTO users (id, name, email, password_hash, email_verified, consent_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user["id"], name, email, password_hash, int(verified), user["created_at"], user["created_at"]),
        )
    return user


def get_user_by_email(email: str) -> Optional[Dict]:
    with connect() as db:
        return db.one("SELECT * FROM users WHERE email = ?", (email,))


def mark_email_verified(user_id: str):
    with connect() as db:
        db.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (user_id,))


def set_password(user_id: str, password_hash: str, keep_sessions: bool = False):
    """Change the password and, unless keep_sessions, sign the user out everywhere."""
    with connect() as db:
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))
        if not keep_sessions:
            db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def get_password_hash(user_id: str) -> Optional[str]:
    with connect() as db:
        row = db.one("SELECT password_hash FROM users WHERE id = ?", (user_id,))
    return row["password_hash"] if row else None


def export_user(user_id: str) -> Dict:
    """Everything stored about one user, for the 'download my data' button."""
    with connect() as db:
        profile = db.one("SELECT id, name, email, email_verified, consent_at, created_at FROM users WHERE id = ?", (user_id,))
        resumes = [_resume(row) for row in db.all(
            "SELECT id, file_name, raw_text, page_count, scanned, ats_score, review_json, structured_json, created_at "
            "FROM resumes WHERE user_id = ? ORDER BY created_at DESC", (user_id,))]
        sessions = db.all("SELECT created_at, expires_at FROM sessions WHERE user_id = ?", (user_id,))
    return {"profile": profile, "resumes": resumes, "sign_ins": sessions}


def delete_user(user_id: str):
    with connect() as db:
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))


# ---------- Sessions ----------
def create_session(token_hash: str, user_id: str, expires_at: str):
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE expires_at < ?", (now(),))
        db.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token_hash, user_id, now(), expires_at),
        )


def get_session_user(token_hash: str) -> Optional[Dict]:
    with connect() as db:
        return db.one(
            """SELECT users.id, users.name, users.email, users.email_verified, users.created_at
               FROM sessions JOIN users ON users.id = sessions.user_id
               WHERE sessions.token_hash = ? AND sessions.expires_at > ?""",
            (token_hash, now()),
        )


def delete_session(token_hash: str):
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


# ---------- Email codes (verification and password reset) ----------
def save_code(user_id: str, purpose: str, code_hash: str, expires_at: str):
    """Store a code, replacing any earlier one for the same purpose."""
    with connect() as db:
        db.execute("DELETE FROM email_codes WHERE user_id = ? AND purpose = ?", (user_id, purpose))
        db.execute(
            "INSERT INTO email_codes (id, user_id, purpose, code_hash, expires_at) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), user_id, purpose, code_hash, expires_at),
        )


def get_code(user_id: str, purpose: str) -> Optional[Dict]:
    with connect() as db:
        return db.one("SELECT * FROM email_codes WHERE user_id = ? AND purpose = ?", (user_id, purpose))


def count_code_attempt(code_id: str):
    with connect() as db:
        db.execute("UPDATE email_codes SET attempts = attempts + 1 WHERE id = ?", (code_id,))


def delete_code(code_id: str):
    with connect() as db:
        db.execute("DELETE FROM email_codes WHERE id = ?", (code_id,))


# ---------- Resumes ----------
def _resume(resume: Optional[Dict]) -> Optional[Dict]:
    if not resume:
        return None
    for field in ("review_json", "structured_json"):
        value = resume.pop(field)
        resume[field[:-5]] = json.loads(value) if value else None
    return resume


def create_resume(user_id: str, file_name: str, raw_text: str, page_count: int, scanned: bool = False) -> str:
    resume_id = str(uuid.uuid4())
    with connect() as db:
        db.execute(
            "INSERT INTO resumes (id, user_id, file_name, raw_text, page_count, scanned, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (resume_id, user_id, file_name, raw_text, page_count, int(scanned), now()),
        )
    return resume_id


def get_resume(resume_id: str, user_id: str) -> Optional[Dict]:
    """A resume, only if it belongs to this user."""
    with connect() as db:
        return _resume(db.one("SELECT * FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user_id)))


def get_latest_resume(user_id: str) -> Optional[Dict]:
    with connect() as db:
        return _resume(db.one(
            "SELECT * FROM resumes WHERE user_id = ? ORDER BY created_at DESC LIMIT 1", (user_id,)
        ))


def list_resumes(user_id: str) -> List[Dict]:
    with connect() as db:
        return db.all(
            "SELECT id, file_name, ats_score, page_count, created_at FROM resumes WHERE user_id = ? ORDER BY created_at DESC",
            (user_id,),
        )


def update_resume(resume_id: str, **fields):
    """Set ats_score, review or structured on a resume."""
    columns = {"ats_score": "ats_score", "review": "review_json", "structured": "structured_json"}
    updates, values = [], []
    for key, value in fields.items():
        updates.append(f"{columns[key]} = ?")
        values.append(value if key == "ats_score" else json.dumps(value))
    with connect() as db:
        db.execute(f"UPDATE resumes SET {', '.join(updates)} WHERE id = ?", (*values, resume_id))


def delete_resume(resume_id: str, user_id: str):
    with connect() as db:
        db.execute("DELETE FROM resumes WHERE id = ? AND user_id = ?", (resume_id, user_id))


# ---------- MongoDB ----------
# With a MongoDB address, every public function above is replaced by its MongoDB twin.
if is_mongo():
    from app.services import mongo_store as _mongo

    for _name in ("init_db", "ping", "count", "clear_all", "create_user", "get_user_by_email", "mark_email_verified",
                  "set_password", "get_password_hash", "export_user", "delete_user", "create_session",
                  "get_session_user", "delete_session", "save_code", "get_code", "count_code_attempt", "delete_code",
                  "create_resume", "get_resume", "get_latest_resume", "list_resumes", "update_resume", "delete_resume"):
        globals()[_name] = getattr(_mongo, _name)
