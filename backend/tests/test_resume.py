from app import config
from app.services import web_scraper
from tests.conftest import make_pdf, sign_up


def upload(client, headers, data, name="cv.pdf"):
    return client.post("/resume/upload", headers=headers, files={"resume": (name, data, "application/pdf")})


def test_upload_and_analysis(client, auth_headers, resume_pdf):
    response = upload(client, auth_headers, resume_pdf)
    assert response.status_code == 200, response.text
    resume_id = response.json()["resume_id"]

    analysis = client.get(f"/resume/{resume_id}/analysis", headers=auth_headers).json()
    assert 0 <= analysis["ats_score"] <= 100
    assert sum(c["max"] for c in analysis["categories"]) == 100
    assert analysis["contact"]["email"] == "riya.sharma@example.com"
    assert "Python" in analysis["skills"]
    assert analysis["review"] is None  # no AI key in tests
    assert analysis["file_name"] == "cv.pdf"

    latest = client.get("/resume/latest", headers=auth_headers).json()
    assert latest["resume_id"] == resume_id
    history = client.get("/auth/me", headers=auth_headers).json()["resumes"]
    assert history[0]["ats_score"] == analysis["ats_score"]


def test_upload_rejects_bad_files(client, auth_headers):
    assert upload(client, auth_headers, b"this is not a pdf at all").status_code == 400
    scanned = upload(client, auth_headers, make_pdf(["x"]))
    assert scanned.status_code == 400
    assert "No text could be read" in scanned.json()["detail"]
    too_big = b"%PDF-1.4\n" + b"0" * (config.MAX_UPLOAD_MB * 1024 * 1024 + 10)
    assert upload(client, auth_headers, too_big).status_code == 413


def test_upload_is_rate_limited(client, auth_headers, resume_pdf):
    for _ in range(10):
        assert upload(client, auth_headers, resume_pdf).status_code == 200
    assert upload(client, auth_headers, resume_pdf).status_code == 429


def test_users_cannot_read_each_others_resumes(client, auth_headers, resume_pdf):
    resume_id = upload(client, auth_headers, resume_pdf).json()["resume_id"]
    other = sign_up(client, email="other@example.com")
    assert client.get(f"/resume/{resume_id}/analysis", headers=other).status_code == 404
    assert client.post(f"/resume/{resume_id}/match", headers=other, json={"job_description": "python"}).status_code == 404
    assert client.delete(f"/resume/{resume_id}", headers=other).status_code == 404
    assert client.get("/resume/latest", headers=other).status_code == 404


def test_job_description_match(client, auth_headers, resume_pdf):
    resume_id = upload(client, auth_headers, resume_pdf).json()["resume_id"]
    result = client.post(f"/resume/{resume_id}/match", headers=auth_headers, json={
        "job_description": "Backend intern with Python, Django, Docker and Kubernetes. Deployment on AWS.",
    }).json()
    assert "Python" in result["matched_skills"] and "Docker" in result["matched_skills"]
    assert "Django" in result["missing_skills"] and "Kubernetes" in result["missing_skills"]
    assert 0 < result["match_score"] < 100


def test_jobs_need_a_resume_and_are_ranked_per_user(client, auth_headers, resume_pdf, monkeypatch):
    assert client.get("/recommend/jobs/all", headers=auth_headers).status_code == 409

    listings = [
        {"title": "Marketing Intern", "company_name": "A", "description": "Social media", "share_link": "https://a"},
        {"title": "Backend Intern", "company_name": "B", "description": "Python, FastAPI and Docker", "share_link": "https://b"},
    ]
    calls = []
    monkeypatch.setattr(config, "SERPAPI_KEY", "test-key")
    monkeypatch.setattr(web_scraper, "_search", lambda query: calls.append(query) or listings)

    upload(client, auth_headers, resume_pdf)
    jobs = client.get("/recommend/jobs/all", headers=auth_headers).json()["jobs"]
    assert jobs[0]["title"] == "Backend Intern"
    assert set(jobs[0]["skills"]) == {"Python", "FastAPI", "Docker"}
    assert jobs[-1]["relevance_score"] == 0

    searches = len(calls)
    client.get("/recommend/jobs/all", headers=auth_headers)
    assert len(calls) == searches, "second request should come from the cache"
    # The cached listings themselves must stay unranked, so nothing leaks between users.
    assert all(job["skills"] == [] for cached in web_scraper._cache.values() for job in cached["jobs"])


def test_generators_fall_back_to_templates_without_ai(client, auth_headers):
    body = {"job_title": "Backend Intern", "company_name": "Acme", "resume_text": "Python and FastAPI projects",
            "job_description": "Python backend internship"}
    email = client.post("/api/generate/email", headers=auth_headers, json=body).json()["data"]
    assert email["generated_by"] == "template" and email["subject"] and email["body"]
    letter = client.post("/api/generate/cover-letter", headers=auth_headers, json=body).json()["data"]
    assert letter["generated_by"] == "template" and letter["word_count"] > 50


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["database"] is True
