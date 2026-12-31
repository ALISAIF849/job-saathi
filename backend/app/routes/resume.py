import logging
import threading
import time
from typing import Dict

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app import config
from app.services import database
from app.services.auth import verified_user as current_user
from app.services.rate_limit import per_user
from app.services.resume_analyzer import ai_review, analyze_resume, match_job_description, structure_resume
from app.services.resume_parser import ResumeError, extract_resume

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/resume", tags=["Resume"])


REVIEW_RETRY_SECONDS = 300
_review_tried: Dict[str, float] = {}
_review_lock = threading.Lock()

reader = per_user("analysis", 120, 3600)


class MatchRequest(BaseModel):
    job_description: str = Field(max_length=30000)


def _may_try_review(resume_id: str) -> bool:
    """A review that failed is retried after a pause, not on every page load (each try is paid AI calls)."""
    current = time.time()
    with _review_lock:
        for stale in [key for key, at in _review_tried.items() if current - at > REVIEW_RETRY_SECONDS]:
            del _review_tried[stale]
        if resume_id in _review_tried:
            return False
        _review_tried[resume_id] = current
        return True


def _own_resume(resume_id: str, user: Dict) -> Dict:
    resume = database.get_resume(resume_id, user["id"])
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found. Upload it again.")
    return resume


def _analysis(resume: Dict, review: bool = True) -> Dict:
    result = analyze_resume(resume["raw_text"], resume["page_count"], scanned=bool(resume["scanned"]))
    if resume["ats_score"] != result["ats_score"]:
        database.update_resume(resume["id"], ats_score=result["ats_score"])
    if review:
        if not resume["review"] and _may_try_review(resume["id"]):
            resume["review"] = ai_review(resume["raw_text"])
            if resume["review"]:
                database.update_resume(resume["id"], review=resume["review"])
        result["review"] = resume["review"]
    result["resume_id"] = resume["id"]
    result["file_name"] = resume["file_name"]
    result["resume_text"] = resume["raw_text"]
    return result


@router.post("/upload")
def upload_resume(
    resume: UploadFile = File(...),
    user: Dict = Depends(per_user("upload", 10, 3600)),
):
    # A plain (not async) handler: reading a PDF can take seconds and must not freeze other requests.
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    data = resume.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"This file is larger than {config.MAX_UPLOAD_MB} MB.")
    try:
        raw_text, page_count, scanned = extract_resume(data, config.MAX_RESUME_PAGES)
    except ResumeError as error:
        raise HTTPException(status_code=400, detail=str(error))

    file_name = "".join(ch for ch in (resume.filename or "resume.pdf") if ch.isprintable())[:120] or "resume.pdf"
    resume_id = database.create_resume(user["id"], file_name, raw_text, page_count, scanned)
    logger.info("Resume %s stored for user %s (%d pages, scanned=%s)", resume_id, user["id"], page_count, scanned)
    return {"resume_id": resume_id, "scanned": scanned, "message": "Resume uploaded."}


@router.get("/latest")
def latest_resume(user: Dict = Depends(reader)):
    """The newest resume's report, so it reappears after signing in."""
    resume = database.get_latest_resume(user["id"])
    if not resume:
        raise HTTPException(status_code=404, detail="No resume uploaded yet.")
    return _analysis(resume)


@router.get("/{resume_id}/analysis")
def resume_analysis(resume_id: str, review: bool = True, user: Dict = Depends(reader)):
    """ATS score with every check behind it, plus an optional written review."""
    return _analysis(_own_resume(resume_id, user), review)


@router.get("/{resume_id}/structured")
def resume_structured(resume_id: str, user: Dict = Depends(per_user("structure", 20, 3600))):
    """The resume split into fields for the LaTeX builder."""
    resume = _own_resume(resume_id, user)
    if not resume["structured"]:
        resume["structured"] = structure_resume(resume["raw_text"])
        if resume["structured"]:
            database.update_resume(resume_id, structured=resume["structured"])
    if not resume["structured"]:
        raise HTTPException(status_code=503, detail="The resume could not be read into the builder right now. Try again.")
    return resume["structured"]


@router.post("/{resume_id}/match")
def resume_match(resume_id: str, request: MatchRequest, user: Dict = Depends(per_user("match", 60, 3600))):
    """Keyword coverage of the resume against a job description."""
    resume = _own_resume(resume_id, user)
    if not request.job_description.strip():
        raise HTTPException(status_code=400, detail="Paste a job description to compare against.")
    return match_job_description(resume["raw_text"], request.job_description[:20000])


@router.delete("/{resume_id}")
def delete_resume(resume_id: str, user: Dict = Depends(current_user)):
    _own_resume(resume_id, user)
    database.delete_resume(resume_id, user["id"])
    return {"message": "Resume deleted."}
