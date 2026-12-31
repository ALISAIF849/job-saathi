import logging
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.services import auth, database, mailer
from app.services.rate_limit import check, per_ip, record

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Auth"])

Email = Field(max_length=254)
Password = Field(max_length=1000)  # the real limit is checked below so the message is a clear one
Code = Field(max_length=12)

BAD_CODE = "That code is wrong or has expired. Request a new one."


class SignupRequest(BaseModel):
    name: str = Field(max_length=200)
    email: str = Email
    password: str = Password
    consent: bool = False


class LoginRequest(BaseModel):
    email: str = Email
    password: str = Password


class CodeRequest(BaseModel):
    code: str = Code


class ForgotRequest(BaseModel):
    email: str = Email


class ResetRequest(BaseModel):
    email: str = Email
    code: str = Code
    password: str = Password


class PasswordRequest(BaseModel):
    current_password: str = Password
    new_password: str = Password


def _public(user: Dict) -> Dict:
    return {"id": user["id"], "name": user["name"], "email": user["email"],
            "email_verified": bool(user["email_verified"]), "created_at": user["created_at"]}


def _check_password(password: str):
    if len(password) < auth.MIN_PASSWORD_LENGTH:
        raise HTTPException(status_code=400, detail=f"Use a password of at least {auth.MIN_PASSWORD_LENGTH} characters.")
    if len(password) > auth.MAX_PASSWORD_LENGTH:
        raise HTTPException(status_code=400, detail=f"Use a password of at most {auth.MAX_PASSWORD_LENGTH} characters.")


def _email(value: str) -> str:
    """A normalised address, or a 400. Run before the address is used as a rate-limit key."""
    email = value.strip().lower()
    if not auth.EMAIL_PATTERN.match(email):
        raise HTTPException(status_code=400, detail="Enter a valid email address.")
    return email


def _email_code(user: Dict, purpose: str):
    if not mailer.send_code(user["email"], user["name"], auth.issue_code(user["id"], purpose), purpose):
        raise HTTPException(status_code=503, detail="The email could not be sent. Try again in a few minutes.")


@router.get("/config")
def auth_config():
    """Tells the frontend whether email features (verification, password reset) are switched on."""
    return {"email_enabled": mailer.enabled()}


@router.post("/signup", dependencies=[Depends(per_ip("signup", 20, 3600))])
def signup(request: SignupRequest):
    name = " ".join(request.name.split())
    if not name:
        raise HTTPException(status_code=400, detail="Enter your name.")
    if not auth.valid_name(name):
        raise HTTPException(status_code=400, detail="Use only letters, spaces, dots, apostrophes and hyphens in your name.")
    email = _email(request.email)
    _check_password(request.password)
    if not request.consent:
        raise HTTPException(status_code=400, detail="Agree to the terms and privacy policy to create an account.")
    # At most a few sign-ups per address, so nobody can be flooded with verification emails.
    check(f"signup:{email}", 5, 3600)
    if database.get_user_by_email(email):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Sign in instead.")

    # Without an email service there is no way to send a code, so accounts start verified.
    user = database.create_user(name, email, auth.hash_password(request.password), verified=not mailer.enabled())
    if mailer.enabled():
        if not mailer.send_code(email, user["name"], auth.issue_code(user["id"], "verify"), "verify"):
            logger.error("Verification email failed for new user %s", user["id"])
    return {"token": auth.start_session(user["id"]), "user": _public(user)}


@router.post("/login", dependencies=[Depends(per_ip("login", 60, 900))])
def login(request: LoginRequest):
    email = _email(request.email)
    # Failed attempts are counted per account. Successful sign-ins are not, so normal use never locks anyone out.
    check(f"login-fail:{email}", 10, 900, record=False)
    user = database.get_user_by_email(email)
    if not user or len(request.password) > auth.MAX_PASSWORD_LENGTH \
            or not auth.verify_password(request.password, user["password_hash"]):
        record(f"login-fail:{email}")
        raise HTTPException(status_code=401, detail="Wrong email or password.")
    if auth.needs_rehash(user["password_hash"]):
        database.set_password(user["id"], auth.hash_password(request.password), keep_sessions=True)
    return {"token": auth.start_session(user["id"]), "user": _public(user)}


@router.post("/logout")
def logout(token: str = Depends(auth.current_token)):
    auth.end_session(token)
    return {"message": "Signed out."}


@router.get("/me")
def me(user: Dict = Depends(auth.current_user)):
    return {"user": _public(user), "resumes": database.list_resumes(user["id"])}


@router.delete("/me")
def delete_account(user: Dict = Depends(auth.current_user)):
    """Delete the account with its sessions and every stored resume."""
    database.delete_user(user["id"])
    return {"message": "Your account and data were deleted."}


@router.get("/export")
def export_my_data(user: Dict = Depends(auth.current_user)):
    """Everything stored about the signed-in user."""
    check(f"export:{user['id']}", 10, 3600)
    return database.export_user(user["id"])


@router.post("/password")
def change_password(request: PasswordRequest, user: Dict = Depends(auth.current_user)):
    """Change the password while signed in. Every other sign-in is ended; a fresh token is returned for this one."""
    check(f"password:{user['id']}", 10, 3600)
    stored = database.get_password_hash(user["id"])
    if not stored or len(request.current_password) > auth.MAX_PASSWORD_LENGTH \
            or not auth.verify_password(request.current_password, stored):
        raise HTTPException(status_code=400, detail="Your current password is not right.")
    _check_password(request.new_password)
    database.set_password(user["id"], auth.hash_password(request.new_password))
    return {"token": auth.start_session(user["id"]), "message": "Your password was changed."}


# ---------- Email verification ----------
@router.post("/verify")
def verify_email(request: CodeRequest, user: Dict = Depends(auth.current_user)):
    if user["email_verified"]:
        return {"user": _public(user)}
    check(f"verify:{user['id']}", 15, 3600)
    if not auth.redeem_code(user["id"], "verify", request.code):
        raise HTTPException(status_code=400, detail=BAD_CODE)
    database.mark_email_verified(user["id"])
    return {"user": _public({**user, "email_verified": 1})}


@router.post("/resend")
def resend_verification(user: Dict = Depends(auth.current_user)):
    if user["email_verified"]:
        return {"message": "Your email is already confirmed."}
    check(f"resend:{user['id']}", 5, 3600)
    _email_code(user, "verify")
    return {"message": f"A new code was sent to {user['email']}."}


# ---------- Password reset ----------
@router.post("/forgot", dependencies=[Depends(per_ip("forgot", 20, 3600))])
def forgot_password(request: ForgotRequest):
    if not mailer.enabled():
        raise HTTPException(status_code=503, detail="Password reset is not available on this server.")
    email = _email(request.email)
    check(f"forgot:{email}", 5, 3600)
    user = database.get_user_by_email(email)
    if user:
        mailer.send_code(email, user["name"], auth.issue_code(user["id"], "reset"), "reset")
    # Same answer whether or not the account exists, so this cannot be used to find registered emails.
    return {"message": "If an account exists for that email, a reset code is on its way."}


@router.post("/reset", dependencies=[Depends(per_ip("reset", 30, 3600))])
def reset_password(request: ResetRequest):
    email = _email(request.email)
    check(f"reset:{email}", 15, 3600)
    _check_password(request.password)
    user = database.get_user_by_email(email)
    if not user or not auth.redeem_code(user["id"], "reset", request.code):
        raise HTTPException(status_code=400, detail=BAD_CODE)
    database.set_password(user["id"], auth.hash_password(request.password))
    # Receiving the code proves the address is theirs.
    database.mark_email_verified(user["id"])
    return {"message": "Your password was changed. Sign in with the new one."}
