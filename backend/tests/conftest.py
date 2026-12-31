"""Tests run against a throwaway database and never call Groq or SerpAPI."""

import os
import sys
import tempfile
from pathlib import Path

# Must be set before the app is imported: empty keys switch the external services off.
os.environ["GROQ_API_KEY"] = ""
os.environ["SERPAPI_KEY"] = ""
os.environ["SERP_API_KEY"] = ""
os.environ["SMTP_HOST"] = ""
os.environ["SENTRY_DSN"] = ""
os.environ["INTERNAL_API_KEY"] = ""
os.environ["ENABLE_DOCS"] = ""
# Set TEST_DATABASE_URL to run the whole suite against PostgreSQL instead of SQLite.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")
os.environ["DATABASE_PATH"] = os.path.join(tempfile.mkdtemp(prefix="jobsaathi-test-"), "test.db")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import database, rate_limit, web_scraper

RESUME_LINES = """Riya Sharma
riya.sharma@example.com | +91 98765 43210 | linkedin.com/in/riya-sharma | github.com/riyasharma
SUMMARY
Third-year Computer Science student seeking a backend or ML internship.
EDUCATION
B.Tech Computer Science, ABC Institute of Technology Aug 2023 - May 2027
EXPERIENCE
Software Intern, Example Labs Jun 2025 - Aug 2025
- Built a FastAPI service handling 12k requests per day with PostgreSQL and Redis
- Reduced API response time by 35% by adding caching and query indexes
- Designed and deployed a monitoring dashboard used by 40 engineers
PROJECTS
Resume Ranker (Python, Scikit-learn, Streamlit)
- Developed a TF-IDF model that ranks resumes against job descriptions
- Deployed with Docker on AWS and used by 200+ users
SKILLS
Python, Java, SQL, FastAPI, React, Docker, AWS, Git, Linux, Machine Learning, Pandas, NumPy
ACHIEVEMENTS
- Finalist, Smart India Hackathon 2025""".splitlines()


def make_pdf(lines) -> bytes:
    """A minimal one-page text PDF."""
    escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines]
    stream = ("BT /F1 10 Tf 12 TL 50 800 Td " + " ".join(f"({line}) Tj T*" for line in escaped) + " ET").encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return out


@pytest.fixture(autouse=True)
def clean_state():
    database.init_db()
    with database.connect() as db:
        db.execute("DELETE FROM users")
    rate_limit.reset()
    web_scraper.clear_cache()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def resume_pdf() -> bytes:
    return make_pdf(RESUME_LINES)


def sign_up(client, email="riya@example.com", password="correct-horse", name="Riya"):
    response = client.post("/auth/signup", json={"name": name, "email": email, "password": password, "consent": True})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.fixture
def auth_headers(client):
    return sign_up(client)
