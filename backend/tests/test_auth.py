from app.services import auth, database
from tests.conftest import sign_up


def test_signup_returns_token_and_stores_hashed_password(client):
    response = client.post("/auth/signup", json={
        "name": "Riya", "email": "Riya@Example.com", "password": "correct-horse", "consent": True,
    })
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "riya@example.com"

    stored = database.get_user_by_email("riya@example.com")
    assert "correct-horse" not in stored["password_hash"]
    assert auth.verify_password("correct-horse", stored["password_hash"])


def test_signup_validation(client):
    base = {"name": "Riya", "email": "riya@example.com", "password": "correct-horse", "consent": True}
    assert client.post("/auth/signup", json={**base, "email": "not-an-email"}).status_code == 400
    assert client.post("/auth/signup", json={**base, "password": "short"}).status_code == 400
    assert client.post("/auth/signup", json={**base, "consent": False}).status_code == 400
    assert client.post("/auth/signup", json={**base, "name": "  "}).status_code == 400


def test_duplicate_email_is_rejected(client):
    sign_up(client)
    response = client.post("/auth/signup", json={
        "name": "Other", "email": "riya@example.com", "password": "another-pass", "consent": True,
    })
    assert response.status_code == 409


def test_login_and_me(client):
    sign_up(client)
    assert client.post("/auth/login", json={"email": "riya@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.post("/auth/login", json={"email": "nobody@example.com", "password": "correct-horse"}).status_code == 401

    login = client.post("/auth/login", json={"email": "riya@example.com", "password": "correct-horse"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['token']}"}
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["user"]["name"] == "Riya"
    assert "password_hash" not in me.json()["user"]


def test_logout_ends_the_session(client, auth_headers):
    assert client.post("/auth/logout", headers=auth_headers).status_code == 200
    assert client.get("/auth/me", headers=auth_headers).status_code == 401


def test_login_is_rate_limited_per_account(client):
    sign_up(client)
    for _ in range(10):
        client.post("/auth/login", json={"email": "riya@example.com", "password": "wrong-pass"})
    blocked = client.post("/auth/login", json={"email": "riya@example.com", "password": "correct-horse"})
    assert blocked.status_code == 429


def test_protected_routes_need_a_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/recommend/jobs/all").status_code == 401
    assert client.post("/chat", json={"message": "hi"}).status_code == 401
    assert client.get("/resume/latest", headers={"Authorization": "Bearer made-up"}).status_code == 401
    assert client.post("/api/generate/email", json={}).status_code == 401


def test_delete_account_removes_user_and_resumes(client, auth_headers, resume_pdf):
    client.post("/resume/upload", headers=auth_headers, files={"resume": ("cv.pdf", resume_pdf, "application/pdf")})
    assert client.delete("/auth/me", headers=auth_headers).status_code == 200
    assert database.get_user_by_email("riya@example.com") is None
    with database.connect() as db:
        assert db.one("SELECT COUNT(*) AS n FROM resumes")["n"] == 0
        assert db.one("SELECT COUNT(*) AS n FROM sessions")["n"] == 0
