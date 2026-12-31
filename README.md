# Job Saathi

*Get your dream job here.*

Job Saathi helps students land internships. It checks a resume the way hiring software reads it, helps rebuild it in LaTeX, and finds live internships that match the skills on it.

It began as AIBIR, an entry for SIH 2025 (AI-Based Internship Recommendation Engine, Ministry of Corporate Affairs).

## What it does

- **Resume check**: an ATS readiness score out of 100 from 24 checks, the fix for every failed check, and a recruiter-style written review.
- **Job description match**: which skills and keywords from a posting the resume is missing.
- **Resume builder**: five LaTeX templates that open directly in Overleaf.
- **Internships**: live listings ranked against the user's resume skills.
- **Career advisor**: a chat that knows the user's resume.
- **Cold email and cover letter**: written for a specific job from the user's background.
- **Accounts**: sign-up and sign-in; each user's resumes and reports are saved. Users can change their password, download everything stored about them, and delete their account.

## How it is built

| Part | Technology |
|---|---|
| Backend | Python, FastAPI; SQLite, PostgreSQL or MongoDB |
| Frontend | Streamlit |
| AI | Groq (model set by `GROQ_MODEL`) |
| Internship listings | Google Jobs through SerpAPI |

## Run it locally

You need Python 3.10 or newer, a [Groq](https://console.groq.com) API key and a [SerpAPI](https://serpapi.com) key.

```bash
# Backend
cd backend
python -m venv venv
venv\Scripts\activate            # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
copy .env.example .env           # then put your two keys in .env
uvicorn app.main:app --port 8001

# Frontend, in a second terminal (its own environment: it needs a newer Streamlit than older installs have)
cd frontend
python -m venv venv
venv\Scripts\activate
pip install -r requirements-streamlit.txt
streamlit run streamlit_app.py --server.port 8507
```

Open http://localhost:8507 and create an account.

## Settings

All settings are environment variables; `backend/.env.example` lists them. The two keys are required. Everything else is optional:

- **Storage.** Set `DATABASE_URL` to a MongoDB (`mongodb+srv://...`) or PostgreSQL (`postgresql://...`) address. Without it, accounts and resumes go to the SQLite file at `DATABASE_PATH`, which must sit on a persistent disk in production.
- **Email.** Set `SMTP_HOST`, `SMTP_USER` and `SMTP_PASSWORD` to make new accounts confirm their email with a code and to switch on password reset. Without them, accounts open immediately and there is no reset.
- **Scanned resumes.** `pip install -r backend/requirements-ocr.txt` adds OCR. Without it, scanned PDFs are rejected with an explanation.
- **Error tracking.** Set `SENTRY_DSN` to send unhandled backend errors to Sentry.
- **Backend lock.** Set the same long random `INTERNAL_API_KEY` on the backend and the frontend, and the backend refuses every other caller. Do this in production.
- **Spending ceilings.** `LLM_DAILY_LIMIT` and `SERPAPI_DAILY_LIMIT` cap paid calls per day across all users.
- **Legal pages.** Set `CONTACT_EMAIL` and `OPERATOR_NAME` on the frontend; they appear in the privacy policy and terms (`frontend/legal.py`).

Security measures and how to report a problem are in [SECURITY.md](SECURITY.md).

## Tests

```bash
cd backend
pip install -r requirements-dev.txt
python -m pytest
python -m pytest ../frontend/tests
```

The tests use a temporary database and never call Groq, SerpAPI or a mail server. GitHub Actions runs them on every push. To run the backend suite against PostgreSQL or MongoDB, set `TEST_DATABASE_URL` to an empty test database first.

`python backend/scripts/score_folder.py <folder of PDFs>` scores every resume in a folder and writes a CSV, for comparing the score against resumes you have judged yourself.

## What is stored

Name, email, a hashed password, and the text of each checked resume with its report. Resume text is sent to Groq to write reviews. Users can delete their account and all of this from the Account tab.

## Known limits

- **The ATS score is an estimate** from this project's own rules, not a real ATS product. It has not been calibrated against a large set of real resumes.
- **The sign-in cookie is readable by scripts on the page.** Streamlit cannot set an HttpOnly cookie, so serve the site over HTTPS only. Sign-ins last 7 days.
- **OCR is approximate.** It reads the first 3 pages of a scanned resume, takes several seconds, and can misread letters. Scanned resumes are capped at 49.
- **One server process.** The rate limiter counts in memory, so run a single backend instance. Scaling out needs a shared limiter such as Redis.
- **SerpAPI's free plan is 250 searches a month.** Each new search query costs 2 and is then reused for an hour.

## Put it online

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/ALISAIF849/job-saathi)

The button deploys the whole app as one free service. [DEPLOYMENT.md](DEPLOYMENT.md) has the steps and other hosts.
