from app.core.ml_engine import extract_skills_from_text
from app.services.rate_limit import check, reset
from app.services.resume_analyzer import analyze_resume, extract_contact, match_job_description
from app.services.web_scraper import build_query

import pytest
from fastapi import HTTPException


def test_skills_use_word_boundaries():
    skills = extract_skills_from_text("Worked on React and reporting for a research team. Stack: Python, SQL.")
    assert "React" in skills and "Python" in skills and "SQL" in skills
    assert "R" not in skills      # 'r' inside other words must not count
    assert "Java" not in extract_skills_from_text("JavaScript developer")
    assert "R" in extract_skills_from_text("Languages: R, Python")


def test_contact_extraction():
    contact = extract_contact("ANITA DESAI\nanita.d@example.org | +91 91234 56789\nlinkedin.com/in/anitad")
    assert contact["name"] == "Anita Desai"
    assert contact["email"] == "anita.d@example.org"
    assert contact["linkedin"] == "linkedin.com/in/anitad"


def test_thin_resume_cannot_score_as_strong():
    text = ("Riya Sharma\nriya@example.com +91 98765 43210 linkedin.com/in/riya github.com/riya\n"
            "Summary\nEducation\nExperience Jun 2025 - Aug 2025\nProjects\nSkills\nAchievements\n"
            "Python, Java, SQL, React, Docker, AWS, Git, Linux, FastAPI, Pandas")
    result = analyze_resume(text, 1)
    assert result["ats_score"] <= 59
    assert result["verdict"] != "Strong"
    assert any(fix["issue"] == "Word count" for fix in result["top_fixes"])


def test_empty_resume_scores_low_and_explains_why():
    result = analyze_resume("", 1)
    assert result["ats_score"] < 20
    assert result["top_fixes"]


def test_match_reports_missing_skills():
    result = match_job_description("Built APIs with Python and Docker", "Need Python, Kubernetes and Docker")
    assert result["missing_skills"] == ["Kubernetes"]
    assert set(result["matched_skills"]) == {"Python", "Docker"}


def test_query_is_built_from_resume_skills():
    assert build_query(None) == "software internship"
    assert build_query("Skills: React, HTML, CSS") == "react internship"
    assert build_query("I enjoy cooking") == "software internship"


def test_rate_limit_blocks_after_limit():
    reset()
    for _ in range(3):
        check("unit:test", 3, 60)
    with pytest.raises(HTTPException) as error:
        check("unit:test", 3, 60)
    assert error.value.status_code == 429
    check("unit:other", 3, 60)  # other keys are unaffected
