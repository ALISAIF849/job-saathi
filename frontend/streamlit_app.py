import base64
import html as html_lib
import os
import re
from collections import Counter
import json
import logging

import pandas as pd
import requests
import streamlit as st

import streamlit.components.v1 as components

from legal import PRIVACY, TERMS
from resume_builder import EXAMPLE, TEMPLATES, build_latex
from styles import CSS, HERO_SCENE, OVERLEAF_BUTTON

st.set_page_config(
    page_title="Job Saathi | Get your dream job here",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="collapsed",
)

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8001")
# Shared secret that proves to the backend that a call comes from this site (same value on both sides).
INTERNAL_API_KEY = os.getenv("INTERNAL_API_KEY", "")
logger = logging.getLogger("jobsaathi.frontend")
SESSION_COOKIE = "jobsaathi_session"
SESSION_COOKIE_DAYS = 7  # matches SESSION_DAYS on the backend


# ==================== HELPERS ====================
def esc(value) -> str:
    """Escape text for use inside our HTML blocks ($ would otherwise start LaTeX)."""
    return html_lib.escape(str(value if value is not None else "")).replace("$", "&#36;")


def html(markup: str):
    """Render an HTML block. Lines are joined so markdown never treats indents as code."""
    st.markdown(" ".join(line.strip() for line in markup.splitlines() if line.strip()), unsafe_allow_html=True)


def tone(ratio: float) -> str:
    return "good" if ratio >= 0.75 else "mid" if ratio >= 0.5 else "bad"


def chips(items, kind: str = "") -> str:
    return '<div class="chips">' + "".join(f'<span class="chip {kind}">{esc(i)}</span>' for i in items) + "</div>"


def visitor_address() -> str:
    """The visitor's network address, used by the backend to limit sign-up and sign-in attempts per person."""
    try:
        forwarded = st.context.headers.get("X-Forwarded-For", "")
        if forwarded:  # the last entry is the one our own proxy added; earlier ones can be faked
            return forwarded.split(",")[-1].strip()[:64]
        return (getattr(st.context, "ip_address", None) or "")[:64]
    except Exception:
        return ""


def service_headers() -> dict:
    headers = {}
    if INTERNAL_API_KEY:
        headers["X-Internal-Key"] = INTERNAL_API_KEY
        address = visitor_address()
        if address:
            headers["X-Client-IP"] = address
    return headers


def api(method: str, path: str, timeout: int = 60, **kwargs):
    """Call the backend as the signed-in user. Raises requests.HTTPError on failure."""
    headers = {**service_headers(), **kwargs.pop("headers", {})}
    if st.session_state.get("token"):
        headers["Authorization"] = f"Bearer {st.session_state.token}"
    response = requests.request(method, f"{BACKEND_URL}{path}", headers=headers, timeout=timeout, **kwargs)
    if response.status_code == 401 and st.session_state.get("token"):
        # The session ended on the server: drop it so the sign-in page shows on the next run.
        st.session_state.token = None
        st.session_state.user = None
        st.session_state.cookie_action = "clear"
    response.raise_for_status()
    return response


@st.cache_data(ttl=300, show_spinner=False)
def fetch_jobs(resume_id: str, _token: str):
    """Internships for one resume. Cached per resume, so users never see each other's lists."""
    response = requests.get(f"{BACKEND_URL}/recommend/jobs/all",
                            headers={**service_headers(), "Authorization": f"Bearer {_token}"}, timeout=90)
    response.raise_for_status()
    return response.json()


def my_jobs():
    return fetch_jobs(st.session_state.student_id, st.session_state.token)


def backend_error(error: Exception) -> str:
    """A message that is safe to show a visitor. Details go to the server log only."""
    if isinstance(error, requests.Timeout):
        return "This is taking longer than usual. Try again in a moment."
    if isinstance(error, requests.ConnectionError):
        logger.error("Backend not reachable: %s", type(error).__name__)
        return "Job Saathi is not reachable right now. Try again in a moment."
    if isinstance(error, requests.HTTPError) and error.response is not None:
        try:
            detail = error.response.json().get("detail")
        except ValueError:
            detail = None
        if isinstance(detail, str) and detail:
            return detail
        if error.response.status_code in (413, 422):
            return "Something you entered is too long or not in the expected form. Shorten it and try again."
    logger.error("Unexpected error: %s: %s", type(error).__name__, str(error)[:300])
    return "Something went wrong. Try again."


def prefill(job: dict, target: str):
    """Copy a listing into the email or cover letter form."""
    prefix = "email" if target == "email" else "cl"
    st.session_state[f"{prefix}_job"] = job.get("title", "")
    st.session_state[f"{prefix}_company"] = job.get("company", "")
    st.session_state[f"{prefix}_job_desc"] = job.get("description", "")
    tab = "Cold email" if target == "email" else "Cover letter"
    st.session_state.notice = f"Listing copied. Open the {tab} tab to generate it."


def load_report(analysis: dict, match=None):
    """Put a resume report into the session and prefill the writing forms from it."""
    st.session_state.student_id = analysis["resume_id"]
    st.session_state.analysis = analysis
    st.session_state.match = match
    st.session_state.file_name = analysis.get("file_name", "your resume")

    contact = analysis.get("contact", {})
    resume_text = analysis.get("resume_text", "")[:4000]
    for key, value in {
        "email_name": contact.get("name", ""), "cl_name": contact.get("name", ""),
        "cl_email": contact.get("email", ""), "cl_phone": contact.get("phone", ""),
        "email_resume": resume_text, "cl_resume": resume_text,
    }.items():
        if value:
            st.session_state[key] = value


def check_resume(resume_file, job_description: str):
    """Upload, score and review one resume."""
    progress = st.empty()
    try:
        progress.info("Reading your resume...")
        upload = api("POST", "/resume/upload", timeout=60,
                     files={"resume": (resume_file.name, resume_file.getvalue(), "application/pdf")})
        resume_id = upload.json()["resume_id"]

        progress.info("Scoring it against ATS checks and writing the review...")
        analysis = api("GET", f"/resume/{resume_id}/analysis", timeout=150).json()

        match = None
        if job_description.strip():
            match = api("POST", f"/resume/{resume_id}/match", timeout=30,
                        json={"job_description": job_description}).json()
    except Exception as error:
        progress.empty()
        st.error(backend_error(error))
        return

    progress.empty()
    load_report(analysis, match)
    st.rerun()


def load_latest_report():
    try:
        load_report(api("GET", "/resume/latest", timeout=150).json())
    except requests.RequestException:
        pass  # no resume yet, or the email is not confirmed yet


def start_session(payload: dict):
    """Remember the signed-in user, in this tab and in the browser, and bring back their latest report."""
    st.session_state.token = payload["token"]
    st.session_state.user = payload["user"]
    st.session_state.cookie_action = "set"
    load_latest_report()


def forget_session(message: str):
    """Clear everything held for this visitor, including the browser cookie."""
    st.session_state.clear()
    st.session_state.notice = message
    st.session_state.cookie_action = "clear"
    st.session_state.cookie_checked = True  # the old cookie is still in this connection's headers


def sign_out(message: str = "You are signed out."):
    try:
        api("POST", "/auth/logout", timeout=15)
    except requests.RequestException:
        pass
    forget_session(message)


def cookie_token():
    """The sign-in token the browser sent when this page connected, if any."""
    try:
        return st.context.cookies.get(SESSION_COOKIE)
    except Exception:
        return None


def restore_session():
    """After a refresh or a new tab, sign the visitor back in from the browser cookie."""
    if st.session_state.get("cookie_checked"):
        return
    st.session_state.cookie_checked = True
    token = cookie_token()
    if not token or not re.fullmatch(r"[A-Za-z0-9_-]{20,200}", token):
        return
    st.session_state.token = token
    try:
        st.session_state.user = api("GET", "/auth/me", timeout=15).json()["user"]
    except requests.RequestException:
        st.session_state.token = None  # expired, or the backend is down
        return
    load_latest_report()


def sync_cookie():
    """Write or remove the browser cookie after a sign-in or sign-out."""
    action = st.session_state.pop("cookie_action", None)
    if action == "set" and st.session_state.get("token"):
        value, max_age = st.session_state.token, SESSION_COOKIE_DAYS * 86400
    elif action == "clear":
        value, max_age = "", 0
    else:
        return
    components.html(
        "<script>try{window.parent.document.cookie='%s=%s; path=/; max-age=%d; SameSite=Lax'"
        "+(window.parent.location.protocol==='https:'?'; Secure':'');}catch(e){}</script>"
        % (SESSION_COOKIE, value, max_age),
        height=0,
    )


@st.cache_data(ttl=20, show_spinner=False)
def service_problem() -> str:
    """A sentence for visitors when the service is not ready, or '' when all is well."""
    try:
        health = requests.get(f"{BACKEND_URL}/health", timeout=8).json()
    except (requests.RequestException, ValueError):
        return "Job Saathi is starting up. Give it a moment and refresh the page."
    if not health.get("database"):
        return ("Job Saathi cannot reach its database right now, so signing in is not possible. "
                "Try again in a few minutes.")
    return ""


@st.cache_data(ttl=120, show_spinner=False)
def email_enabled() -> bool:
    """Whether the server can send email (confirmation codes and password resets)."""
    try:
        return bool(requests.get(f"{BACKEND_URL}/auth/config", headers=service_headers(), timeout=10).json().get("email_enabled"))
    except (requests.RequestException, ValueError):
        return False


def render_forgot_password():
    with st.expander("Forgot your password?"):
        st.caption("We email a code to the address on your account. Enter it here with a new password.")
        with st.form("auth_forgot"):
            email = st.text_input("Email on your account", key="auth_forgot_email")
            asked = st.form_submit_button("Email me a reset code", use_container_width=True)
        if asked:
            try:
                st.session_state.reset_email = email.strip().lower()
                st.success(api("POST", "/auth/forgot", json={"email": email}).json()["message"])
            except Exception as error:
                st.error(backend_error(error))
        if st.session_state.get("reset_email"):
            with st.form("auth_reset"):
                code = st.text_input("Code from the email", key="auth_reset_code", max_chars=8)
                password = st.text_input("New password (at least 8 characters)", type="password", key="auth_reset_password")
                changed = st.form_submit_button("Change password", use_container_width=True)
            if changed:
                try:
                    message = api("POST", "/auth/reset", json={
                        "email": st.session_state.reset_email, "code": code.strip(), "password": password,
                    }).json()["message"]
                    st.session_state.reset_email = None
                    st.success(message)
                except Exception as error:
                    st.error(backend_error(error))


def render_verify_email():
    """Shown instead of the app until a new account confirms its email address."""
    user = st.session_state.user
    _, middle, _ = st.columns([1, 1.4, 1])
    with middle:
        html(f"""
        <h1 class="hero-title" style="font-size: 40px;">Confirm your email.</h1>
        <p class="hero-lead">We sent a 6-digit code to <b>{esc(user["email"])}</b>.
        Enter it below to open your account. The code works for a short time, so check your spam folder too.</p>
        """)
        with st.form("auth_verify"):
            code = st.text_input("6-digit code", key="auth_verify_code", max_chars=6)
            confirmed = st.form_submit_button("Confirm email", use_container_width=True)
        if confirmed:
            try:
                st.session_state.user = api("POST", "/auth/verify", json={"code": code.strip()}).json()["user"]
                st.session_state.notice = "Email confirmed. Welcome to Job Saathi."
                st.rerun()
            except Exception as error:
                st.error(backend_error(error))
        resend, leave = st.columns(2)
        with resend:
            if st.button("Send a new code", use_container_width=True, key="auth_verify_resend"):
                try:
                    st.success(api("POST", "/auth/resend", timeout=30).json()["message"])
                except Exception as error:
                    st.error(backend_error(error))
        with leave:
            if st.button("Sign out", use_container_width=True, key="auth_verify_sign_out"):
                sign_out()
                st.rerun()


def render_legal():
    with st.expander("Privacy policy"):
        st.markdown(PRIVACY.replace("$", "\\$"))
    with st.expander("Terms of use"):
        st.markdown(TERMS.replace("$", "\\$"))


def render_sign_in():
    left, right = st.columns([1.1, 0.9], gap="large")
    with left:
        html("""
        <h1 class="hero-title">Get your dream job here.</h1>
        <p class="hero-lead">Job Saathi checks your resume the way hiring software reads it, helps you rebuild it,
        and finds internships that match your skills.</p>
        """)
        html(HERO_SCENE)
    with right:
        sign_in_tab, sign_up_tab = st.tabs(["Sign in", "Create account"])
        with sign_in_tab:
            with st.form("auth_sign_in"):
                email = st.text_input("Email", key="auth_in_email")
                password = st.text_input("Password", type="password", key="auth_in_password")
                submitted = st.form_submit_button("Sign in", use_container_width=True)
            if submitted:
                try:
                    start_session(api("POST", "/auth/login", json={"email": email, "password": password}).json())
                    st.rerun()
                except Exception as error:
                    st.error(backend_error(error))
            if email_enabled():
                render_forgot_password()
        with sign_up_tab:
            with st.form("auth_sign_up"):
                name = st.text_input("Full name", key="auth_up_name")
                email = st.text_input("Email", key="auth_up_email")
                password = st.text_input("Password (at least 8 characters)", type="password", key="auth_up_password")
                consent = st.checkbox(
                    "I am 18 or older and agree to the terms of use and privacy policy below. Job Saathi stores my "
                    "account and resume text, and sends resume text to its AI provider (Groq) to write reviews. "
                    "I can download or delete my data at any time.",
                    key="auth_up_consent",
                )
                submitted = st.form_submit_button("Create account", use_container_width=True)
            if submitted:
                try:
                    start_session(api("POST", "/auth/signup", json={
                        "name": name, "email": email, "password": password, "consent": consent,
                    }).json())
                    st.rerun()
                except Exception as error:
                    st.error(backend_error(error))
        render_legal()
        html("""
        <ul class="hero-points" style="margin-top: 22px;">
          <li><span class="tick"></span><span>ATS score with the exact checks behind it and how to fix each one.</span></li>
          <li><span class="tick"></span><span>Resume builder with five LaTeX templates that open in Overleaf.</span></li>
          <li><span class="tick"></span><span>Live internships ranked against the skills on your resume.</span></li>
        </ul>
        """)


# ==================== PAGE CHROME ====================
st.markdown(CSS, unsafe_allow_html=True)

for key, default in {"analysis": None, "match": None, "student_id": None, "chat": [], "notice": None,
                     "token": None, "user": None}.items():
    st.session_state.setdefault(key, default)

if not st.session_state.token:
    restore_session()

# Streamlit forgets a form field's value on any run that stops before the field is drawn
# (st.rerun in an earlier tab). Re-assigning the value keeps it.
for key in list(st.session_state.keys()):
    if key.startswith(("rb_", "email_", "cl_")):
        st.session_state[key] = st.session_state[key]

if st.session_state.notice:
    st.toast(st.session_state.notice)
    st.session_state.notice = None

html("""
<div class="topbar">
  <div class="brand">
    <div class="brand-mark">JS</div>
    <div><div class="brand-name">Job Saathi</div><div class="brand-sub">Get your dream job here</div></div>
  </div>
  __NOTE__
</div>
""".replace("__NOTE__", f'<div class="topbar-note">Signed in as {esc(st.session_state.user["name"])}</div>'
            if st.session_state.user else ""))

sync_cookie()

if not st.session_state.token:
    if service_problem():
        st.error(service_problem())
    render_sign_in()
    html('<p class="foot">Job Saathi. Scores are estimates and no substitute for a recruiter\'s read.</p>')
    st.stop()

if not st.session_state.user.get("email_verified", True):
    render_verify_email()
    st.stop()

tab_resume, tab_builder, tab_jobs, tab_advisor, tab_market, tab_email, tab_cover, tab_account = st.tabs(
    ["Resume check", "Resume builder", "Internships", "Career advisor", "Market", "Cold email", "Cover letter", "Account"]
)


# ==================== RESUME CHECK ====================
def render_upload():
    left, right = st.columns([1.05, 1], gap="large")
    with left:
        html("""
        <h1 class="hero-title">Check your resume.</h1>
        <p class="hero-lead">See it the way hiring software reads it. Upload a PDF for an ATS score,
        the exact checks behind it, a recruiter-style review, and internships ranked against your skills.</p>
        """)
        with st.form("resume_form"):
            resume_file = st.file_uploader("Your resume (PDF)", type=["pdf"])
            with st.expander("Applying for a specific role? Add the job description"):
                job_description = st.text_area(
                    "Job description", height=140, label_visibility="collapsed",
                    placeholder="Paste the job description to see which of its keywords your resume covers.",
                )
            submitted = st.form_submit_button("Check my resume", use_container_width=True)
        if submitted:
            if resume_file:
                check_resume(resume_file, job_description)
            else:
                st.warning("Choose a PDF resume first.")
        html("""
        <ul class="hero-points">
          <li><span class="tick"></span><span>Scored on 24 checks across contact details, sections, keywords, impact, length and parseability.</span></li>
          <li><span class="tick"></span><span>Every lost point comes with the fix that wins it back.</span></li>
          <li><span class="tick"></span><span>Weak bullets rewritten, without inventing numbers you don't have.</span></li>
        </ul>
        """)
    with right:
        html(HERO_SCENE)


def render_report(analysis: dict):
    if analysis.get("scanned"):
        st.warning("This PDF is a scan or a photo, so we read it with OCR. Most hiring software will see an empty "
                   "page, which is why the score is capped at 49. Export a text PDF from Word, Google Docs or "
                   "Overleaf and check it again.")
    score = analysis["ats_score"]
    score_tone = tone(score / 100)
    ring_color = {"good": "#0E9F6E", "mid": "#D97706", "bad": "#DC3B45"}[score_tone]
    circumference = 2 * 3.14159 * 70
    dash = circumference * score / 100

    head, action = st.columns([4, 1])
    with head:
        html(f"<h3>Report for {esc(st.session_state.get('file_name', 'your resume'))}</h3>")
    with action:
        if st.button("Check another resume", use_container_width=True):
            for key in ("analysis", "match", "student_id"):
                st.session_state[key] = None
            st.rerun()

    left, right = st.columns([1, 1.15], gap="medium")
    with left:
        html(f"""
        <div class="glass" style="min-height: 262px; display: grid; align-items: center;">
          <div class="score-wrap">
            <div class="ring">
              <svg viewBox="0 0 162 162">
                <circle cx="81" cy="81" r="70" fill="none" stroke="rgba(15,23,42,0.08)" stroke-width="13"/>
                <circle cx="81" cy="81" r="70" fill="none" stroke="{ring_color}" stroke-width="13" stroke-linecap="butt"
                        stroke-dasharray="{dash:.1f} {circumference:.1f}"/>
              </svg>
              <div class="num"><div><b>{score}</b><span>out of 100</span></div></div>
            </div>
            <div style="flex: 1; min-width: 180px;">
              <p class="verdict">{esc(analysis['verdict'])}</p>
              <p class="fine">ATS readiness score. It is an estimate from the checks on this page;
              each company's applicant tracking system behaves a little differently.</p>
            </div>
          </div>
        </div>
        """)
    with right:
        rows = ""
        for category in analysis["categories"]:
            ratio = category["score"] / category["max"]
            rows += f"""
            <div class="bar-row">
              <span>{esc(category['name'])}</span>
              <div class="track"><div class="fill {tone(ratio)}" style="width: {ratio * 100:.0f}%"></div></div>
              <span class="val">{category['score']}/{category['max']}</span>
            </div>"""
        html(f'<div class="glass" style="min-height: 262px;"><h4>Where the score comes from</h4>{rows}</div>')

    stats = analysis["stats"]
    html(f"""
    <div class="stats">
      <div class="stat"><b>{stats['word_count']}</b><span>Words</span></div>
      <div class="stat"><b>{stats['page_count']}</b><span>Pages</span></div>
      <div class="stat"><b>{stats['bullet_count']}</b><span>Bullet points</span></div>
      <div class="stat"><b>{stats['action_verbs']}</b><span>Action verbs</span></div>
      <div class="stat"><b>{stats['metric_lines']}</b><span>Lines with numbers</span></div>
    </div>
    """)

    review = analysis.get("review")
    fixes = analysis.get("top_fixes", [])
    left, right = st.columns([1, 1], gap="medium")
    with left:
        if fixes:
            items = "".join(
                f"""<div class="fix-item"><span class="fix-n">{n}</span>
                <div><b>{esc(fix['fix'])}</b><small>{esc(fix['area'])}: {esc(fix['issue'].lower())}</small></div></div>"""
                for n, fix in enumerate(fixes, 1)
            )
            html(f'<div class="glass"><h4>Fix these first</h4>{items}</div>')
        else:
            html('<div class="glass"><h4>Fix these first</h4><p>Every check passed. Nothing to fix here.</p></div>')
    with right:
        skills = analysis.get("skills", [])
        body = chips(skills) if skills else "<p>No technical skills were recognised. If the PDF is a scan or image, export a text PDF instead.</p>"
        roles = ""
        if review and review.get("suggested_roles"):
            roles = '<h4 style="margin-top: 20px;">Roles this resume fits</h4>' + chips(review["suggested_roles"], "role")
        html(f'<div class="glass"><h4>Skills found ({len(skills)})</h4>{body}{roles}</div>')

    # ----- Written review -----
    st.markdown("### Recruiter review")
    if review:
        strengths = "".join(
            f'<div class="check"><span class="mark ok"></span><div>{esc(s)}</div></div>' for s in review["strengths"]
        )
        improvements = "".join(
            f"""<div class="check"><span class="mark no"></span>
            <div>{esc(i['issue'])}<small class="how">{esc(i['fix'])}</small></div></div>"""
            for i in review["improvements"]
        )
        html(f'<div class="glass"><p style="margin: 0; font-size: 1.04rem;">{esc(review["summary"])}</p></div>')
        left, right = st.columns(2, gap="medium")
        with left:
            html(f'<div class="glass"><h4>What works</h4>{strengths}</div>')
        with right:
            html(f'<div class="glass"><h4>What to improve</h4>{improvements}</div>')
        if review.get("rewrites"):
            rewrites = "".join(
                f"""<div class="rewrite"><div class="was"><small>Your line</small>{esc(r['before'])}</div>
                <div class="now"><small>Stronger version</small>{esc(r['after'])}</div></div>"""
                for r in review["rewrites"]
            )
            html(f"""<div class="glass"><h4>Bullet rewrites</h4>{rewrites}
                 <p class="fine" style="margin: 4px 0 0;">Replace placeholders like [X%] with your real numbers.</p></div>""")
    else:
        st.info("The written review is unavailable right now. The score and checks above do not depend on it.")

    # ----- Job match -----
    st.markdown("### Match against a job description")
    match = st.session_state.match
    with st.form("match_form"):
        job_description = st.text_area(
            "Job description", height=130,
            placeholder="Paste a job description to see which of its skills and keywords your resume is missing.",
        )
        compare = st.form_submit_button("Compare with my resume")
    if compare:
        try:
            result = api("POST", f"/resume/{st.session_state.student_id}/match",
                json={"job_description": job_description}, timeout=30,
            )
            result.raise_for_status()
            match = st.session_state.match = result.json()
        except Exception as error:
            st.error(backend_error(error))
    if match:
        match_tone = tone(match["match_score"] / 100)
        blocks = ""
        for title, items, kind in [
            ("Skills you already show", match["matched_skills"], "have"),
            ("Skills the job asks for that are missing", match["missing_skills"], "miss"),
            ("Other keywords covered", match["matched_keywords"], "have"),
            ("Other keywords missing", match["missing_keywords"], "miss"),
        ]:
            if items:
                blocks += f'<p style="margin: 16px 0 8px; font-weight: 600;">{title}</p>{chips(items, kind)}'
        html(f"""
        <div class="glass">
          <div class="bar-row" style="grid-template-columns: 170px 1fr 56px; margin-bottom: 4px;">
            <span style="font-weight: 600;">Job match</span>
            <div class="track"><div class="fill {match_tone}" style="width: {match['match_score']}%"></div></div>
            <span class="val t-{match_tone}">{match['match_score']}%</span>
          </div>
          {blocks}
          <p class="fine" style="margin: 16px 0 0;">Only add a missing skill if you really have it.</p>
        </div>
        """)

    # ----- All checks -----
    st.markdown("### Every check")
    for category in analysis["categories"]:
        passed = sum(1 for c in category["checks"] if c["passed"])
        with st.expander(f"{category['name']}: {category['score']} of {category['max']} points, {passed}/{len(category['checks'])} checks passed"):
            rows = ""
            for check in category["checks"]:
                mark = "ok" if check["passed"] else "no"
                how = f'<small class="how">{esc(check["fix"])}</small>' if check["fix"] else ""
                rows += f"""<div class="check"><span class="mark {mark}"></span>
                <div><b>{esc(check['label'])}</b><small>{esc(check['detail'])}</small>{how}</div></div>"""
            html(f"<div>{rows}</div>")


with tab_resume:
    if st.session_state.analysis:
        render_report(st.session_state.analysis)
    else:
        render_upload()


# ==================== RESUME BUILDER ====================
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "templates")
SIMPLE_FIELDS = ["name", "email", "phone", "location", "linkedin", "github", "website", "summary", "skills", "achievements"]
LIST_FIELDS = {
    "education": ["school", "degree", "dates", "grade", "details"],
    "experience": ["role", "company", "dates", "location", "bullets"],
    "projects": ["name", "tech", "link", "bullets"],
}


def set_builder(data: dict):
    """Load resume details into the builder form."""
    for field in SIMPLE_FIELDS:
        st.session_state[f"rb_{field}"] = data.get(field, "") or ""
    for section, fields in LIST_FIELDS.items():
        items = (data.get(section) or [])[:5]
        st.session_state[f"rb_n_{section}"] = max(len(items), 1)
        for i in range(5):
            item = items[i] if i < len(items) else {}
            for field in fields:
                st.session_state[f"rb_{section}_{i}_{field}"] = item.get(field, "") or ""


def fill_builder_from_resume():
    try:
        response = api("GET", f"/resume/{st.session_state.student_id}/structured", timeout=150)
        response.raise_for_status()
        set_builder(response.json())
        st.session_state.notice = "Filled in from your resume. Check each section before you export."
    except Exception as error:
        st.session_state.notice = backend_error(error)


def choose_template(template_id: str):
    st.session_state.rb_template = template_id


@st.cache_data(show_spinner=False)
def template_preview(template_id: str) -> str:
    """The template's preview image as a data URI."""
    path = os.path.join(ASSETS, f"{template_id}.png")
    if not os.path.exists(path):
        return ""
    with open(path, "rb") as image:
        return "data:image/png;base64," + base64.b64encode(image.read()).decode()


def collect_builder() -> dict:
    data = {field: st.session_state.get(f"rb_{field}", "") for field in SIMPLE_FIELDS}
    for section, fields in LIST_FIELDS.items():
        data[section] = [
            {field: st.session_state.get(f"rb_{section}_{i}_{field}", "") for field in fields}
            for i in range(int(st.session_state.get(f"rb_n_{section}", 1)))
        ]
    return data


with tab_builder:
    st.session_state.setdefault("rb_template", "classic")
    for section in LIST_FIELDS:
        st.session_state.setdefault(f"rb_n_{section}", 1)

    st.markdown("### Build your resume in LaTeX")
    html('<p class="section-lead">Pick a template, fill in your details, and get LaTeX code that opens straight in Overleaf. '
         'Every template is single-column and text-based, so ATS software can read it.</p>')

    st.markdown("#### Templates")
    for column, (template_id, template) in zip(st.columns(len(TEMPLATES), gap="medium"), TEMPLATES.items()):
        with column:
            html(f"""<img class="tpl-img" src="{template_preview(template_id)}" alt="Preview of the {esc(template['name'])} template">
                 <p class="tpl-name">{esc(template['name'])}</p>
                 <span class="tpl-for">{esc(template['best_for'])}</span>
                 <p class="tpl-blurb">{esc(template['blurb'])}</p>""")
            selected = st.session_state.rb_template == template_id
            st.button("Selected" if selected else "Use this template", key=f"tpl_{template_id}",
                      type="primary" if selected else "secondary", use_container_width=True,
                      on_click=choose_template, args=(template_id,))

    st.write("")
    form_col, code_col = st.columns([1, 1], gap="large")

    with form_col:
        st.markdown("#### Your details")
        a1, a2, a3 = st.columns(3)
        with a1:
            st.button("Use my resume", on_click=fill_builder_from_resume, use_container_width=True,
                      disabled=not st.session_state.student_id,
                      help=None if st.session_state.student_id else "Check a resume in the Resume check tab first.")
        with a2:
            st.button("Load example", on_click=set_builder, args=(EXAMPLE,), use_container_width=True)
        with a3:
            st.button("Clear", on_click=set_builder, args=({},), use_container_width=True)

        with st.expander("Contact", expanded=True):
            c1, c2 = st.columns(2)
            with c1:
                st.text_input("Full name", key="rb_name", placeholder="Your Name")
                st.text_input("Email", key="rb_email")
                st.text_input("Phone", key="rb_phone")
                st.text_input("City, country", key="rb_location")
            with c2:
                st.text_input("LinkedIn", key="rb_linkedin", placeholder="linkedin.com/in/you")
                st.text_input("GitHub", key="rb_github", placeholder="github.com/you")
                st.text_input("Website or portfolio", key="rb_website")
        with st.expander("Summary"):
            st.text_area("Two or three lines on who you are and what you want", key="rb_summary", height=90)
        with st.expander("Education"):
            st.number_input("Number of entries", 1, 5, key="rb_n_education")
            for i in range(int(st.session_state.rb_n_education)):
                c1, c2 = st.columns(2)
                with c1:
                    st.text_input("College or school", key=f"rb_education_{i}_school")
                    st.text_input("Degree", key=f"rb_education_{i}_degree")
                with c2:
                    st.text_input("Dates", key=f"rb_education_{i}_dates", placeholder="Aug 2023 - May 2027")
                    st.text_input("Grade", key=f"rb_education_{i}_grade", placeholder="CGPA 8.6/10")
                st.text_area("Details, one per line (optional)", key=f"rb_education_{i}_details", height=68)
        with st.expander("Experience"):
            st.number_input("Number of entries", 1, 5, key="rb_n_experience")
            for i in range(int(st.session_state.rb_n_experience)):
                c1, c2 = st.columns(2)
                with c1:
                    st.text_input("Role", key=f"rb_experience_{i}_role")
                    st.text_input("Company", key=f"rb_experience_{i}_company")
                with c2:
                    st.text_input("Dates", key=f"rb_experience_{i}_dates", placeholder="Jun 2025 - Aug 2025")
                    st.text_input("Location", key=f"rb_experience_{i}_location")
                st.text_area("What you did, one bullet per line", key=f"rb_experience_{i}_bullets", height=110)
        with st.expander("Projects"):
            st.number_input("Number of entries", 1, 5, key="rb_n_projects")
            for i in range(int(st.session_state.rb_n_projects)):
                c1, c2 = st.columns(2)
                with c1:
                    st.text_input("Project name", key=f"rb_projects_{i}_name")
                    st.text_input("Link (optional)", key=f"rb_projects_{i}_link")
                with c2:
                    st.text_input("Tech used", key=f"rb_projects_{i}_tech", placeholder="Python, FastAPI, React")
                st.text_area("What you built, one bullet per line", key=f"rb_projects_{i}_bullets", height=100)
        with st.expander("Skills"):
            st.text_area("One group per line", key="rb_skills", height=100,
                         placeholder="Languages: Python, Java, SQL\nFrameworks: FastAPI, React\nTools: Docker, Git, AWS")
        with st.expander("Achievements"):
            st.text_area("One per line", key="rb_achievements", height=90)

    with code_col:
        template = TEMPLATES[st.session_state.rb_template]
        st.markdown(f"#### LaTeX code, {template['name']} template")
        builder_data = collect_builder()
        latex = build_latex(builder_data, st.session_state.rb_template)
        file_stem = re.sub(r"[^A-Za-z0-9]+", "_", builder_data.get("name") or "resume").strip("_") or "resume"

        b1, b2 = st.columns(2)
        with b1:
            components.html(
                OVERLEAF_BUTTON.replace("__SNIP__", html_lib.escape(latex)).replace("__NAME__", html_lib.escape(file_stem)),
                height=52,
            )
        with b2:
            st.download_button("Download .tex file", latex, file_name=f"{file_stem}.tex", use_container_width=True)
        st.code(latex, language="latex", line_numbers=False)
        html("""
        <div class="glass">
          <h4>How to get the PDF</h4>
          <ol class="steps">
            <li><span>Press "Open in Overleaf". It creates a new project with this code (you need a free Overleaf account).</span></li>
            <li><span>Overleaf compiles it automatically. Edit the text there if you want to fine-tune it.</span></li>
            <li><span>Use Overleaf's download button to save the PDF, then run it through the Resume check tab.</span></li>
          </ol>
        </div>
        """)


# ==================== INTERNSHIPS ====================
with tab_jobs:
    st.markdown("### Live internships")
    ranked = bool(st.session_state.analysis)
    jobs = None
    if not ranked:
        html("""
        <div class="glass">
          <h4>Check your resume to unlock internships</h4>
          <p style="margin: 0;">Listings are searched and ranked using the skills on your resume.
          Upload it in the Resume check tab and they will appear here.</p>
        </div>
        """)
    else:
        html('<p class="section-lead">Ranked by how many of your resume skills each listing mentions.</p>')
        try:
            data = my_jobs()
            jobs = data.get("jobs", [])
        except Exception as error:
            st.error(backend_error(error))

    if jobs is not None and not jobs:
        st.warning("No internships could be loaded right now. Try again in a little while.")
    elif jobs:
        c1, c2, c3 = st.columns([3, 1.4, 1])
        with c1:
            query = st.text_input("Search", placeholder="Search by title, company or keyword", label_visibility="collapsed")
        with c2:
            sort_by = st.selectbox("Sort", ["Best match", "Company A to Z", "Title A to Z"], label_visibility="collapsed")
        with c3:
            if st.button("Refresh", use_container_width=True):
                fetch_jobs.clear()
                st.rerun()

        if query:
            q = query.lower()
            jobs = [j for j in jobs if q in f"{j.get('title', '')} {j.get('company', '')} {j.get('description', '')}".lower()]
        if sort_by == "Company A to Z":
            jobs = sorted(jobs, key=lambda j: j.get("company", "").lower())
        elif sort_by == "Title A to Z":
            jobs = sorted(jobs, key=lambda j: j.get("title", "").lower())

        st.caption(f"{len(jobs)} of {data.get('total_jobs', len(jobs))} listings")
        for idx, job in enumerate(jobs):
            description = job.get("description", "")
            snippet = description[:260].rsplit(" ", 1)[0] + "..." if len(description) > 260 else description
            salary = job.get("salary") or ""
            pay = f'<span class="pay">{esc(salary)}</span>' if salary and salary != "Not specified" else ""
            matched = job.get("skills") or []
            matched_html = (
                f'<p style="margin: 0 0 8px; font-size: 0.85rem; color: var(--muted);">Matches {len(matched)} of your skills</p>{chips(matched, "have")}'
                if ranked and matched else ""
            )
            html(f"""
            <div class="glass job lift">
              <div class="job-top">
                <div>
                  <h4>{esc(job.get('title', 'Untitled role'))}</h4>
                  <div class="org"><b>{esc(job.get('company') or 'Company not listed')}</b>, {esc(job.get('location') or 'India')}</div>
                </div>
                <div style="text-align: right;"><span class="badge">{esc(job.get('source', 'Web'))}</span><div style="margin-top: 8px;">{pay}</div></div>
              </div>
              <p class="desc">{esc(snippet)}</p>
              {matched_html}
            </div>
            """)
            b1, b2, b3, _ = st.columns([1, 1, 1.2, 2.4])
            with b1:
                link = str(job.get("link") or "")
                if link.lower().startswith(("https://", "http://")):
                    st.link_button("View listing", link, use_container_width=True)
            with b2:
                st.button("Draft email", key=f"mail_{idx}", on_click=prefill, args=(job, "email"), use_container_width=True)
            with b3:
                st.button("Draft cover letter", key=f"cover_{idx}", on_click=prefill, args=(job, "cover"), use_container_width=True)
            st.write("")


# ==================== CAREER ADVISOR ====================
def ask_advisor(question: str):
    analysis = st.session_state.analysis
    context = None
    if analysis:
        context = (
            f"Skills: {', '.join(analysis.get('skills', [])) or 'none detected'}. "
            f"ATS score: {analysis['ats_score']}/100 ({analysis['verdict']}). "
            f"Top gaps: {'; '.join(f['issue'] for f in analysis.get('top_fixes', [])[:4]) or 'none'}."
        )
    try:
        response = api("POST", f"/chat",
            json={"message": question, "history": st.session_state.chat[-8:], "context": context},
            timeout=90,
        )
        response.raise_for_status()
        answer = response.json().get("response", "")
    except Exception as error:
        answer = backend_error(error)
    st.session_state.chat.append({"role": "user", "content": question})
    st.session_state.chat.append({"role": "assistant", "content": answer})


with tab_advisor:
    head, action = st.columns([5, 1])
    with head:
        st.markdown("### Career advisor")
    with action:
        if st.session_state.chat and st.button("Clear chat", use_container_width=True):
            st.session_state.chat = []
            st.rerun()
    html('<p class="section-lead">' + (
        "Ask anything about internships, skills or interviews. Answers take your resume into account."
        if st.session_state.analysis else
        "Ask anything about internships, skills or interviews. Check your resume first for advice specific to you."
    ) + "</p>")

    for message in st.session_state.chat:
        with st.chat_message(message["role"]):
            st.markdown(message["content"].replace("$", "\\$"))

    pending = None
    if not st.session_state.chat:
        starters = [
            "How do I land an internship paying 50k a month?",
            "What should I learn next for the roles I fit?",
            "How should I prepare for a technical interview?",
        ]
        for column, starter in zip(st.columns(3), starters):
            with column:
                if st.button(starter, use_container_width=True, key=f"starter_{starter}"):
                    pending = starter

    with st.form("advisor_form", clear_on_submit=True):
        c1, c2 = st.columns([6, 1])
        with c1:
            question = st.text_input("Your question", placeholder="Type your question", label_visibility="collapsed")
        with c2:
            sent = st.form_submit_button("Send", use_container_width=True)
    if sent and question.strip():
        pending = question.strip()
    if pending:
        with st.spinner("Thinking..."):
            ask_advisor(pending)
        st.rerun()


# ==================== MARKET ====================
with tab_market:
    st.markdown("### Internship market snapshot")
    html('<p class="section-lead">Built from the listings currently loaded in the Internships tab.</p>')
    market, listings = {}, []
    if st.session_state.analysis:
        try:
            market = my_jobs()
            listings = market.get("jobs", [])
        except Exception as error:
            st.error(backend_error(error))

    if listings:
        companies = Counter(j.get("company") or "Not listed" for j in listings)
        locations = Counter((j.get("location") or "India").split(",")[0].strip() for j in listings)
        sources = market.get("by_source", {})
        html(f"""
        <div class="stats" style="grid-template-columns: repeat(4, 1fr);">
          <div class="stat"><b>{len(listings)}</b><span>Open listings</span></div>
          <div class="stat"><b>{len(companies)}</b><span>Companies hiring</span></div>
          <div class="stat"><b>{len(locations)}</b><span>Locations</span></div>
          <div class="stat"><b>{len(sources)}</b><span>Sources</span></div>
        </div>
        """)
        left, right = st.columns(2, gap="medium")
        with left:
            st.markdown("#### Listings by location")
            frame = pd.DataFrame(locations.most_common(8), columns=["Location", "Listings"]).set_index("Location")
            st.bar_chart(frame, color="#0F172A")
        with right:
            st.markdown("#### Listings by source")
            frame = pd.DataFrame(list(sources.items()), columns=["Source", "Listings"]).set_index("Source")
            st.bar_chart(frame, color="#2447F9")
    else:
        st.info("Check a resume first. The snapshot is built from the internships found for it.")


# ==================== COLD EMAIL ====================
with tab_email:
    st.markdown("### Cold email to a recruiter")
    html('<p class="section-lead">Use "Draft email" on any internship to fill this in automatically.</p>')
    left, right = st.columns(2, gap="medium")
    with left:
        email_job_title = st.text_input("Job title", placeholder="Software Engineer Intern", key="email_job")
        email_company = st.text_input("Company", placeholder="Company name", key="email_company")
        email_recruiter = st.text_input("Recruiter name (optional)", key="email_recruiter")
        email_your_name = st.text_input("Your name", key="email_name")
    with right:
        email_job_desc = st.text_area("Job description", placeholder="Paste the job description", height=132, key="email_job_desc")
        email_resume_text = st.text_area("Your skills and experience", placeholder="Filled in from your resume after a check", height=132, key="email_resume")

    if st.button("Generate email", key="gen_email", type="primary"):
        if email_job_title and email_company and email_job_desc and email_resume_text:
            try:
                response = api("POST", f"/api/generate/email",
                    json={
                        "job_title": email_job_title, "company_name": email_company,
                        "recruiter_name": email_recruiter or None, "resume_text": email_resume_text,
                        "job_description": email_job_desc, "user_name": email_your_name or "Candidate",
                    }, timeout=60,
                )
                response.raise_for_status()
                email = response.json()["data"]
                subjects = [email["subject"]]
                try:
                    extra = api("GET", f"/api/generate/email-subjects",
                        params={"job_title": email_job_title, "company_name": email_company, "count": 3}, timeout=30,
                    )
                    subjects += [s for s in extra.json()["data"]["subjects"] if s not in subjects]
                except Exception:
                    pass
                st.session_state.email_result = {"subjects": subjects, "body": email["body"]}
            except Exception as error:
                st.error(backend_error(error))
        else:
            st.warning("Fill in the job title, company, job description and your experience.")

    if st.session_state.get("email_result"):
        result = st.session_state.email_result
        st.selectbox("Subject line", result["subjects"])
        st.text_area("Email", value=result["body"], height=340)
        st.download_button("Download as text", result["body"], file_name="cold_email.txt")


# ==================== COVER LETTER ====================
with tab_cover:
    st.markdown("### Cover letter")
    html('<p class="section-lead">Use "Draft cover letter" on any internship to fill this in automatically.</p>')
    left, right = st.columns(2, gap="medium")
    with left:
        cl_your_name = st.text_input("Full name", key="cl_name")
        cl_email = st.text_input("Email", key="cl_email")
        cl_phone = st.text_input("Phone", key="cl_phone")
    with right:
        cl_job_title = st.text_input("Job title", placeholder="Software Engineer Intern", key="cl_job")
        cl_company = st.text_input("Company", placeholder="Company name", key="cl_company")
    left, right = st.columns(2, gap="medium")
    with left:
        cl_job_desc = st.text_area("Job description", placeholder="Paste the job description", height=132, key="cl_job_desc")
    with right:
        cl_resume_text = st.text_area("Your background", placeholder="Filled in from your resume after a check", height=132, key="cl_resume")

    if st.button("Generate cover letter", key="gen_cl", type="primary"):
        if cl_job_title and cl_company and cl_job_desc and cl_resume_text:
            try:
                response = api("POST", f"/api/generate/cover-letter",
                    json={
                        "job_title": cl_job_title, "company_name": cl_company,
                        "resume_text": cl_resume_text, "job_description": cl_job_desc,
                        "user_name": cl_your_name or "Candidate",
                        "user_email": cl_email or "your.email@example.com",
                        "user_phone": cl_phone or "+91-XXXX-XXXX-XX",
                    }, timeout=60,
                )
                response.raise_for_status()
                st.session_state.cover_result = response.json()["data"]
            except Exception as error:
                st.error(backend_error(error))
        else:
            st.warning("Fill in the job title, company, job description and your background.")

    if st.session_state.get("cover_result"):
        result = st.session_state.cover_result
        words = result.get("word_count", 0)
        length_note = "a good length" if 250 <= words <= 400 else "shorter than the usual 250 to 400" if words < 250 else "longer than the usual 250 to 400"
        st.text_area("Cover letter", value=result["cover_letter"], height=420)
        st.caption(f"{words} words, {length_note}.")
        st.download_button("Download as text", result["cover_letter"], file_name="cover_letter.txt")


# ==================== ACCOUNT ====================
with tab_account:
    user = st.session_state.user
    st.markdown("### Your account")
    left, right = st.columns([1, 1.4], gap="medium")
    with left:
        html(f"""
        <div class="glass">
          <h4>{esc(user['name'])}</h4>
          <p style="margin: 0;">{esc(user['email'])}</p>
          <p class="fine" style="margin: 6px 0 0;">Member since {esc(user['created_at'][:10])}</p>
        </div>
        """)
        if st.button("Sign out", use_container_width=True):
            sign_out()
            st.rerun()
        with st.expander("Change password"):
            with st.form("account_password", clear_on_submit=True):
                current = st.text_input("Current password", type="password", key="account_pw_current")
                new = st.text_input("New password (at least 8 characters)", type="password", key="account_pw_new")
                change = st.form_submit_button("Change password", use_container_width=True)
            if change:
                try:
                    reply = api("POST", "/auth/password", timeout=30,
                                json={"current_password": current, "new_password": new}).json()
                    st.session_state.token = reply["token"]
                    st.session_state.cookie_action = "set"
                    st.session_state.notice = "Password changed. Other devices were signed out."
                    st.rerun()
                except Exception as error:
                    st.error(backend_error(error))
        with st.expander("Download my data"):
            st.write("A file with everything Job Saathi stores about you: your profile, resume text and reports.")
            if st.button("Prepare my data", key="account_export"):
                try:
                    st.session_state.export_json = json.dumps(
                        api("GET", "/auth/export", timeout=60).json(), indent=2, ensure_ascii=False)
                except Exception as error:
                    st.error(backend_error(error))
            if st.session_state.get("export_json"):
                st.download_button("Download as JSON", st.session_state.export_json,
                                   file_name="job-saathi-my-data.json", mime="application/json")
        with st.expander("Delete my account"):
            st.write("This permanently deletes your account and every resume and report stored with it.")
            sure = st.checkbox("I understand this cannot be undone", key="account_delete_sure")
            if st.button("Delete my account and data", disabled=not sure):
                try:
                    api("DELETE", "/auth/me", timeout=30)
                    fetch_jobs.clear()
                    forget_session("Your account and data were deleted.")
                    st.rerun()
                except Exception as error:
                    st.error(backend_error(error))
        render_legal()
    with right:
        st.markdown("#### Resumes you have checked")
        try:
            history = api("GET", "/auth/me", timeout=30).json()["resumes"]
        except Exception as error:
            history = []
            st.error(backend_error(error))
        if history:
            rows = "".join(
                f"""<div class="check"><span class="mark ok"></span>
                <div><b>{esc(item['file_name'])}</b>
                <small>ATS score {esc(item['ats_score'] if item['ats_score'] is not None else 'not scored')},
                {esc(item['page_count'])} page(s), checked on {esc(item['created_at'][:10])}</small></div></div>"""
                for item in history
            )
            html(f'<div class="glass">{rows}</div>')
        else:
            st.info("No resumes yet. Check one in the Resume check tab.")
        html("""<p class="fine">What is stored: your name, email, a hashed password, and the text of each resume you check
             with its report. Resume text is sent to Groq to write reviews. Nothing is shared with employers.</p>""")


html('<p class="foot">Job Saathi. Scores are estimates and no substitute for a recruiter\'s read.</p>')
