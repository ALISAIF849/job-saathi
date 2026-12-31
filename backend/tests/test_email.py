"""Email verification and password reset, with the mail server replaced by a list."""

import pytest

from app.services import mailer
from tests.conftest import sign_up


@pytest.fixture
def outbox(monkeypatch):
    """Switch email on and collect what would have been sent."""
    sent = []

    def fake_send_code(to, name, code, purpose):
        sent.append({"to": to, "code": code, "purpose": purpose})
        return True

    monkeypatch.setattr(mailer, "enabled", lambda: True)
    monkeypatch.setattr(mailer, "send_code", fake_send_code)
    return sent


def test_accounts_start_verified_when_email_is_off(client):
    headers = sign_up(client)
    assert client.get("/auth/config").json() == {"email_enabled": False}
    assert client.get("/auth/me", headers=headers).json()["user"]["email_verified"] is True


def test_new_account_must_confirm_email(client, outbox, resume_pdf):
    headers = sign_up(client)
    assert outbox[-1]["purpose"] == "verify" and outbox[-1]["to"] == "riya@example.com"
    assert client.get("/auth/me", headers=headers).json()["user"]["email_verified"] is False

    files = {"resume": ("resume.pdf", resume_pdf, "application/pdf")}
    blocked = client.post("/resume/upload", files=files, headers=headers)
    assert blocked.status_code == 403

    wrong = "000000" if outbox[-1]["code"] != "000000" else "111111"
    assert client.post("/auth/verify", json={"code": wrong}, headers=headers).status_code == 400

    confirmed = client.post("/auth/verify", json={"code": outbox[-1]["code"]}, headers=headers)
    assert confirmed.status_code == 200 and confirmed.json()["user"]["email_verified"] is True
    assert client.post("/resume/upload", files=files, headers=headers).status_code == 200


def test_code_cannot_be_used_twice_and_resend_replaces_it(client, outbox):
    headers = sign_up(client)
    first = outbox[-1]["code"]
    assert client.post("/auth/resend", headers=headers).status_code == 200
    second = outbox[-1]["code"]
    if first != second:
        assert client.post("/auth/verify", json={"code": first}, headers=headers).status_code == 400
    assert client.post("/auth/verify", json={"code": second}, headers=headers).status_code == 200


def test_code_locks_after_too_many_wrong_guesses(client, outbox):
    headers = sign_up(client)
    code = outbox[-1]["code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert client.post("/auth/verify", json={"code": wrong}, headers=headers).status_code == 400
    assert client.post("/auth/verify", json={"code": code}, headers=headers).status_code == 400


def test_password_reset(client, outbox):
    old_headers = sign_up(client, password="correct-horse")

    assert client.post("/auth/forgot", json={"email": "riya@example.com"}).status_code == 200
    reset = outbox[-1]
    assert reset["purpose"] == "reset"

    bad = client.post("/auth/reset", json={"email": "riya@example.com", "code": "nope", "password": "battery-staple"})
    assert bad.status_code == 400

    done = client.post("/auth/reset", json={"email": "riya@example.com", "code": reset["code"], "password": "battery-staple"})
    assert done.status_code == 200

    # Old sessions and the old password stop working; the new password signs in.
    assert client.get("/auth/me", headers=old_headers).status_code == 401
    assert client.post("/auth/login", json={"email": "riya@example.com", "password": "correct-horse"}).status_code == 401
    signed_in = client.post("/auth/login", json={"email": "riya@example.com", "password": "battery-staple"})
    assert signed_in.status_code == 200 and signed_in.json()["user"]["email_verified"] is True


def test_forgot_does_not_reveal_whether_an_account_exists(client, outbox):
    sign_up(client)
    count = len(outbox)
    known = client.post("/auth/forgot", json={"email": "riya@example.com"})
    unknown = client.post("/auth/forgot", json={"email": "nobody@example.com"})
    assert known.status_code == unknown.status_code == 200
    assert known.json() == unknown.json()
    assert len(outbox) == count + 1


def test_reset_is_unavailable_without_email(client):
    assert client.post("/auth/forgot", json={"email": "riya@example.com"}).status_code == 503
