from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.services import database
from app.services.rate_limit import per_user
from app.services.web_scraper import jobs_for_resume

router = APIRouter(prefix="/recommend", tags=["Internships"])


@router.get("/jobs/all", response_model=Dict[str, Any])
def get_jobs(user: Dict = Depends(per_user("jobs", 60, 3600))):
    """Live internships ranked against the signed-in user's latest resume."""
    resume = database.get_latest_resume(user["id"])
    if not resume:
        raise HTTPException(status_code=409, detail="Check a resume first to see internships.")

    jobs = jobs_for_resume(resume["raw_text"])
    by_source: Dict[str, int] = {}
    for job in jobs:
        by_source[job["source"]] = by_source.get(job["source"], 0) + 1

    return {"total_jobs": len(jobs), "jobs": jobs, "by_source": by_source}
