# Job Saathi backend

FastAPI service. Every route except `/`, `/health`, `/auth/signup` and `/auth/login` needs an `Authorization: Bearer <token>` header from sign-up or sign-in.

## Layout

- `app/main.py`: app setup, request logging, `/health`
- `app/config.py`: settings read from the environment
- `app/routes/auth.py`: sign-up, sign-in, sign-out, account, delete account
- `app/routes/resume.py`: upload, analysis, builder fields, job description match
- `app/routes/recommend.py`: internships ranked against the user's latest resume
- `app/routes/chat.py`: career advisor
- `app/routes/generate.py`: cold email and cover letter
- `app/services/database.py`: SQLite storage (users, sessions, resumes)
- `app/services/auth.py`: password hashing and sessions
- `app/services/rate_limit.py`: per-user request limits
- `app/services/resume_analyzer.py`: ATS scoring and AI review
- `app/services/web_scraper.py`: SerpAPI listings, cached per search query
- `tests/`: pytest suite

## Run

```bash
pip install -r requirements.txt
copy .env.example .env    # add GROQ_API_KEY and SERPAPI_KEY
uvicorn app.main:app --port 8001
```

## Test

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Limits per user, per hour

| Action | Limit |
|---|---|
| Resume uploads | 10 |
| Internship requests | 60 |
| Advisor messages | 40 |
| Emails and cover letters | 30 |
| Builder imports | 20 |
| Report views | 120 |
| Job description matches | 60 |
| Data exports, password changes | 10 |
| Wrong passwords per account | 10 per 15 minutes |
| Sign-ups per network address | 20 |

Across all users there are also daily ceilings on paid calls: `LLM_DAILY_LIMIT` (default 3000) and `SERPAPI_DAILY_LIMIT` (default 40).
