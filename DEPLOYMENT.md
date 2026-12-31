# Deploying Job Saathi

Job Saathi is two services: the FastAPI backend and the Streamlit frontend. The backend has to keep accounts and resumes somewhere that survives a redeploy. Pick one:

- **PostgreSQL (works on free hosting).** Create a free database at [neon.tech](https://neon.tech) or [supabase.com](https://supabase.com), copy its connection string, and set it as `DATABASE_URL`. No disk is needed.
- **SQLite on a persistent disk.** Leave `DATABASE_URL` empty and point `DATABASE_PATH` at the disk. Without a disk, every redeploy deletes all users.

## Before you deploy

1. Create fresh API keys at [console.groq.com](https://console.groq.com) and [serpapi.com](https://serpapi.com/manage-api-key). Do not reuse keys that were ever committed, pasted into a chat, or shared.
2. Make a shared secret for the two services: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Set it as `INTERNAL_API_KEY` on **both** the backend and the frontend.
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
| `DATABASE_URL` | One of these two | PostgreSQL address, e.g. `postgresql://user:password@host/db?sslmode=require` |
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

## Option 1: Render

`render.yaml` describes both services and the backend's disk.

1. Push the repository to GitHub.
2. On [render.com](https://render.com), choose **New > Blueprint** and select the repository.
3. Enter `GROQ_API_KEY` and `SERPAPI_KEY` when asked. Render generates the backend's `INTERNAL_API_KEY`; copy that value into the frontend's `INTERNAL_API_KEY`. Fill in `DATABASE_URL`, the `SMTP_*` values and `SENTRY_DSN` if you use them, or leave them empty.
4. After the first deploy, set the frontend's `BACKEND_URL` to the backend's real address if it differs.

Persistent disks are a paid Render feature. On the free plan, set `DATABASE_URL` and delete the `disk:` block and `DATABASE_PATH` from `render.yaml`; otherwise the database is wiped on each deploy.

To read scanned resumes, change the backend build command to `cd backend && pip install -r requirements.txt -r requirements-ocr.txt`. OCR needs about 1 GB of memory, more than Render's free plan gives.

## Option 2: Docker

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
