"""
Cold email and cover letter generation.
"""

import logging
from typing import Dict, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.services import ai_writer
from app.services.email_cover_letter_generator import generate_email_subject_variations, generate_follow_up_email
from app.services.rate_limit import per_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/generate", tags=["Generate"])
writer = per_user("generate", 30, 3600)


Short = Field(max_length=200)
Long = Field(max_length=30000)


class EmailRequest(BaseModel):
    job_title: str = Short
    company_name: str = Short
    recruiter_name: Optional[str] = Field(default=None, max_length=100)
    resume_text: str = Long
    job_description: str = Long
    user_name: str = Field(default="Candidate", max_length=100)


class CoverLetterRequest(BaseModel):
    job_title: str = Short
    company_name: str = Short
    resume_text: str = Long
    job_description: str = Long
    user_name: str = Field(default="Candidate", max_length=100)
    user_email: str = Field(default="your.email@example.com", max_length=254)
    user_phone: str = Field(default="+91-XXXX-XXXX-XX", max_length=40)


class FollowUpEmailRequest(BaseModel):
    recruiter_name: Optional[str] = Field(default=None, max_length=100)
    company_name: str = Short
    user_name: str = Field(default="Candidate", max_length=100)
    days_since: int = Field(default=3, ge=0, le=365)


@router.post("/email")
def generate_email(request: EmailRequest, user: Dict = Depends(writer)):
    """A cold email written for this job and this candidate."""
    data = ai_writer.cold_email(
        job_title=request.job_title, company_name=request.company_name, recruiter_name=request.recruiter_name,
        resume_text=request.resume_text, job_description=request.job_description, user_name=request.user_name,
    )
    logger.info("Cold email written (%s) for user %s", data["generated_by"], user["id"])
    return {"status": "success", "data": data}


@router.post("/cover-letter")
def generate_cover_letter_endpoint(request: CoverLetterRequest, user: Dict = Depends(writer)):
    """A cover letter written for this job and this candidate."""
    data = ai_writer.cover_letter(
        job_title=request.job_title, company_name=request.company_name, resume_text=request.resume_text,
        job_description=request.job_description, user_name=request.user_name,
        user_email=request.user_email, user_phone=request.user_phone,
    )
    logger.info("Cover letter written (%s) for user %s", data["generated_by"], user["id"])
    return {"status": "success", "data": data}


@router.get("/email-subjects")
def get_email_subjects(job_title: str, company_name: str, count: int = 3, user: Dict = Depends(writer)):
    """Alternative subject lines."""
    subjects = generate_email_subject_variations(job_title=job_title[:200], company_name=company_name[:200],
                                                 count=max(1, min(count, 5)))
    return {"status": "success", "data": {"subjects": subjects, "count": len(subjects)}}


@router.post("/follow-up-email")
def generate_followup(request: FollowUpEmailRequest, user: Dict = Depends(writer)):
    """A follow-up email for an earlier application."""
    data = generate_follow_up_email(
        recruiter_name=request.recruiter_name, company_name=request.company_name,
        user_name=request.user_name, days_since=request.days_since,
    )
    return {"status": "success", "data": data}
