# Deploying Job Saathi

Job Saathi is two services: the FastAPI backend and the Streamlit frontend. The backend has to keep accounts and resumes somewhere that survives a redeploy. Pick one:

- **MongoDB Atlas or PostgreSQL (works on free hosting).** Use a free [MongoDB Atlas](https://www.mongodb.com/atlas) cluster (`mongodb+srv://...`) or a free PostgreSQL database from [neon.tech](https://neon.tech) (`postgresql://...`). Set its connection string as `DATABASE_URL`. No disk is needed.
- **SQLite on a persistent disk.** Leave `DATABASE_URL` empty and point `DATABASE_PATH` at the disk. Without a disk, every redeploy deletes all users.

## Before you deploy

1. Create fresh API keys at [console.groq.com](https://console.groq.com) and [serpapi.com](https://serpapi.com/manage-api-key). Do not reuse keys that were ever committed, pasted into a chat, or shared.
2. Make a shared secret for the two services: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Set it as `INTERNAL_API_KEY` on **both** the backend and the frontend. (Skip this for the one-click Render deploy, which does it itself.)
3. Set up email (`SMTP_*`). Without it anyone can create accounts with addresses they do not own, and nobody can reset a forgotten password.
4. Set `CONTACT_EMAIL` and `OPERATOR_NAME` on the frontend, read `frontend/legal.py`, and have the privacy policy and terms reviewed for where you operate.
5. Run the tests: `cd backend && python -m pytest`.

## Environment variables

Backend:

| Variable | Required | Purpose |
|---|---|---|
| `GROQ_API_KEY` | Yes | AI reviews, advisor, emails, cover letters |
| `SERPAPI_KEY` | Yes | Live internship listings |
| `INTERNAL_API_KEY` | Yes in production | Shared secret; the backend refuses callers that do not send it. Same value on the frontend |
| `DATABASE_URL` | One of these two | MongoDB address (`mongodb+srv://user:password@cluster/jobsaathi`) or PostgreSQL address (`postgresql://user:password@host/db?sslmode=require`) |
| `DATABASE_PATH` | One of these two | SQLite file on a persistent disk, e.g. `/var/data/jobsaathi.db`. Ignored when `DATABASE_URL` is set |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | No | Email. With these set, new accounts confirm their email and password reset is on |
| `SENTRY_DSN` | No | Sends unhandled errors to [sentry.io](https://sentry.io) |
| `OCR_ENABLED` | No | `false` switches OCR off even if its packages are installed |
| `LLM_DAILY_LIMIT` | No | Most AI calls per day across all users (default 3000, 0 = no ceiling) |
| `SERPAPI_DAILY_LIMIT` | No | Most job searches per day (default 40; the free plan is 250 a month) |
| `ENABLE_DOCS` | No | `true` shows the API pages at `/docs`. Keep off in production |
| `GROQ_MODEL` | No | Change when Groq retires the default model |
| `JOB_CACHE_MINUTES` | No | How long listings are reused (default 60) |
| `SESSION_DAYS` | No | Days before a sign-in expires (default 7) |
| `MAX_UPLOAD_MB` | No | Largest resume upload (default 5) |

Frontend:

| Variable | Required | Purpose |
|---|---|---|
| `BACKEND_URL` | Yes | Address of the backend, e.g. `https://jobsaathi-backend.onrender.com` |
| `INTERNAL_API_KEY` | Yes in production | Must equal the backend's value |
| `CONTACT_EMAIL`, `OPERATOR_NAME` | Yes in production | Shown in the privacy policy and terms |

## Option 1: Render, one click (free)

`render.yaml` runs the whole app as one free service. `serve.py` starts the backend privately inside it and the site on the public port, so `INTERNAL_API_KEY` and `BACKEND_URL` need no setup.

1. Get a cloud database address. **MongoDB Atlas:** in your cluster press **Connect > Drivers**, copy the `mongodb+srv://` string, put your database user's password in place of `<db_password>`, and add `/jobsaathi` before the `?`. Under **Network Access**, allow `0.0.0.0/0` so Render can reach it. **Or PostgreSQL:** create a free database at [neon.tech](https://neon.tech) and copy its `postgresql://` string. A MongoDB running on your own computer will not work: Render cannot reach it.
2. Open **https://render.com/deploy?repo=https://github.com/ALISAIF849/job-saathi** and sign in with GitHub.
3. Fill in `GROQ_API_KEY`, `SERPAPI_KEY` and `DATABASE_URL` (the database address). Add `CONTACT_EMAIL` and `OPERATOR_NAME`; leave the rest empty unless you use them.
4. Press **Apply**. The first build takes about five minutes. The link is `https://job-saathi.onrender.com` or similar, shown at the top of the service page.

Things to know about the free plan:

- The service sleeps after 15 minutes without visitors, and the next visit waits about a minute while it wakes. Open the link yourself shortly before someone important does, or use a paid instance.
- It has 512 MB of memory, enough for the app without OCR.
- Without `DATABASE_URL`, every sleep or redeploy deletes all accounts.

To run the two halves as separate services instead, set `INTERNAL_API_KEY` to the same value on both, `BACKEND_URL` on the frontend, and use the start commands under Option 3.

## Option 2: Docker

The root `Dockerfile` builds the same single service (`docker build -t job-saathi . && docker run -p 8507:8507 --env-file backend/.env job-saathi`), which is what Hugging Face Spaces, Fly.io and Railway can run. The compose file below runs the two halves as separate containers.

```bash
# .env in the project root:
#   GROQ_API_KEY=...
#   SERPAPI_KEY=...
#   INTERNAL_API_KEY=<long random string>
docker compose up --build
```

The frontend is on http://localhost:8507. The backend is reachable only from the same machine (http://127.0.0.1:8001) and from the frontend container. Both containers run as an unprivileged user. The database lives in the `jobsaathi-data` volume; if that volume was created by an older image running as root, run `docker compose down -v` once (this deletes its data) or fix its ownership.

## Option 3: Railway

Create two services from the repository.

- **Backend**: start command `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Add the backend variables, attach a volume, and point `DATABASE_PATH` at it.
- **Frontend**: start command `cd frontend && streamlit run streamlit_app.py --server.port $PORT --server.address 0.0.0.0`. Set `BACKEND_URL`.

## After deploying

- Open `<backend>/health`. It should report `"status": "ok"`. The backend's startup log line says which of AI, jobs, email and OCR are on.
- Open `<backend>/auth/config` in a browser. It must answer 403: that proves the backend only accepts the frontend.
- Create an account, check a resume, and confirm internships load. With email on, confirm the code arrives and try "Forgot your password?".
- Serve both services over HTTPS only; passwords and sign-in tokens travel between them, and the sign-in cookie is only marked secure on HTTPS.
- Keep the backend on a single instance. The rate limiter counts per process.
- Back up the database regularly.

## Troubleshooting

- **No internships**: `SERPAPI_KEY` is missing, wrong, or out of monthly searches. The backend log says which.
- **"The AI model configured on the server is no longer available"**: set `GROQ_MODEL` to a model your key can use.
- **Everyone is signed out after a deploy**: set `DATABASE_URL`, or put `DATABASE_PATH` on a persistent disk.
- **No verification email arrives**: the backend log has the SMTP error. Gmail needs an app password, not the account password.
- **Scanned resumes are rejected**: `requirements-ocr.txt` is not installed; the startup log shows `OCR: off`.
- **Every page says "Job Saathi is not reachable" or actions fail with 403**: `INTERNAL_API_KEY` differs between the two services.
- **Internships stop appearing late in the day**: the `SERPAPI_DAILY_LIMIT` ceiling was reached; it resets after 24 hours.
