"""MongoDB storage. Used when DATABASE_URL starts with mongodb:// or mongodb+srv://.

Offers the same functions as database.py and returns rows in the same shape, so the rest of
the app does not know which database it is talking to.
"""

import threading
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

from app import config

DEFAULT_DATABASE = "jobsaathi"
COLLECTIONS = ("users", "sessions", "email_codes", "resumes")

_client = None
_lock = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _db():
    """The database named in the address, or 'jobsaathi'. One pooled client is shared by all requests."""
    global _client
    if _client is None:
        with _lock:
            if _client is None:
                from pymongo import MongoClient
                _client = MongoClient(config.DATABASE_URL, serverSelectionTimeoutMS=10000, tz_aware=True)
    return _client.get_default_database(default=DEFAULT_DATABASE)


def _row(document: Optional[Dict], fields=None) -> Optional[Dict]:
    """A stored document as the app expects it: 'id' instead of Mongo's '_id'."""
    if not document:
        return None
    row = {"id": document["_id"], **{key: value for key, value in document.items() if key != "_id"}}
    return {key: row.get(key) for key in fields} if fields else row


def init_db():
    db = _db()
    db.users.create_index("email", unique=True)
    db.sessions.create_index("user_id")
    db.email_codes.create_index([("user_id", 1), ("purpose", 1)])
    db.resumes.create_index([("user_id", 1), ("created_at", -1)])


def ping():
    _db().command("ping")


def count(table: str) -> int:
    return _db()[table].count_documents({})


def clear_all():
    for name in COLLECTIONS:
        _db()[name].delete_many({})


# ---------- Users ----------
USER_FIELDS = ("id", "name", "email", "email_verified", "created_at")


def create_user(name: str, email: str, password_hash: str, verified: bool) -> Dict:
    user = {"id": str(uuid.uuid4()), "name": name, "email": email, "email_verified": int(verified), "created_at": now()}
    _db().users.insert_one({"_id": user["id"], "name": name, "email": email, "password_hash": password_hash,
                            "email_verified": int(verified), "consent_at": user["created_at"],
                            "created_at": user["created_at"]})
    return user


def get_user_by_email(email: str) -> Optional[Dict]:
    return _row(_db().users.find_one({"email": email}))


def mark_email_verified(user_id: str):
    _db().users.update_one({"_id": user_id}, {"$set": {"email_verified": 1}})


def set_password(user_id: str, password_hash: str, keep_sessions: bool = False):
    db = _db()
    db.users.update_one({"_id": user_id}, {"$set": {"password_hash": password_hash}})
    if not keep_sessions:
        db.sessions.delete_many({"user_id": user_id})


def get_password_hash(user_id: str) -> Optional[str]:
    user = _db().users.find_one({"_id": user_id}, {"password_hash": 1})
    return user["password_hash"] if user else None


def export_user(user_id: str) -> Dict:
    db = _db()
    profile = _row(db.users.find_one({"_id": user_id}),
                   ("id", "name", "email", "email_verified", "consent_at", "created_at"))
    resumes = [_row(doc, RESUME_FIELDS[:1] + RESUME_FIELDS[2:])
               for doc in db.resumes.find({"user_id": user_id}).sort("created_at", -1)]
    sessions = [{"created_at": doc["created_at"], "expires_at": doc["expires_at"]}
                for doc in db.sessions.find({"user_id": user_id})]
    return {"profile": profile, "resumes": resumes, "sign_ins": sessions}


def delete_user(user_id: str):
    """Mongo has no cascading deletes, so everything the user owns is removed here."""
    db = _db()
    for name in ("sessions", "email_codes", "resumes"):
        db[name].delete_many({"user_id": user_id})
    db.users.delete_one({"_id": user_id})


# ---------- Sessions ----------
def create_session(token_hash: str, user_id: str, expires_at: str):
    db = _db()
    db.sessions.delete_many({"expires_at": {"$lt": now()}})
    db.sessions.insert_one({"_id": token_hash, "user_id": user_id, "created_at": now(), "expires_at": expires_at})


def get_session_user(token_hash: str) -> Optional[Dict]:
    db = _db()
    session = db.sessions.find_one({"_id": token_hash, "expires_at": {"$gt": now()}})
    if not session:
        return None
    return _row(db.users.find_one({"_id": session["user_id"]}), USER_FIELDS)


def delete_session(token_hash: str):
    _db().sessions.delete_one({"_id": token_hash})


# ---------- Email codes ----------
def save_code(user_id: str, purpose: str, code_hash: str, expires_at: str):
    db = _db()
    db.email_codes.delete_many({"user_id": user_id, "purpose": purpose})
    db.email_codes.insert_one({"_id": str(uuid.uuid4()), "user_id": user_id, "purpose": purpose,
                               "code_hash": code_hash, "attempts": 0, "expires_at": expires_at})


def get_code(user_id: str, purpose: str) -> Optional[Dict]:
    return _row(_db().email_codes.find_one({"user_id": user_id, "purpose": purpose}))


def count_code_attempt(code_id: str):
    _db().email_codes.update_one({"_id": code_id}, {"$inc": {"attempts": 1}})


def delete_code(code_id: str):
    _db().email_codes.delete_one({"_id": code_id})


# ---------- Resumes ----------
RESUME_FIELDS = ("id", "user_id", "file_name", "raw_text", "page_count", "scanned", "ats_score",
                 "review", "structured", "created_at")


def create_resume(user_id: str, file_name: str, raw_text: str, page_count: int, scanned: bool = False) -> str:
    resume_id = str(uuid.uuid4())
    _db().resumes.insert_one({"_id": resume_id, "user_id": user_id, "file_name": file_name, "raw_text": raw_text,
                              "page_count": page_count, "scanned": int(scanned), "ats_score": None,
                              "review": None, "structured": None, "created_at": now()})
    return resume_id


def get_resume(resume_id: str, user_id: str) -> Optional[Dict]:
    """A resume, only if it belongs to this user."""
    return _row(_db().resumes.find_one({"_id": resume_id, "user_id": user_id}), RESUME_FIELDS)


def get_latest_resume(user_id: str) -> Optional[Dict]:
    return _row(_db().resumes.find_one({"user_id": user_id}, sort=[("created_at", -1)]), RESUME_FIELDS)


def list_resumes(user_id: str) -> List[Dict]:
    fields = ("id", "file_name", "ats_score", "page_count", "created_at")
    return [_row(doc, fields) for doc in _db().resumes.find({"user_id": user_id}).sort("created_at", -1)]


def update_resume(resume_id: str, **fields):
    """Set ats_score, review or structured on a resume."""
    allowed = {key: value for key, value in fields.items() if key in ("ats_score", "review", "structured")}
    if allowed:
        _db().resumes.update_one({"_id": resume_id}, {"$set": allowed})


def delete_resume(resume_id: str, user_id: str):
    _db().resumes.delete_one({"_id": resume_id, "user_id": user_id})
