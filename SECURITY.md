# Security

## Reporting a problem

Email the address in the app's privacy policy (`CONTACT_EMAIL`) with what you found and how to reproduce it. Please do not open a public issue for a vulnerability.

## What protects users

| Area | Measure |
|---|---|
| Passwords | scrypt (N=32768, r=8, p=3) with a per-user salt; the cost is stored with each hash and older hashes are upgraded at sign-in |
| Sign-ins | Random 256-bit tokens, stored only as SHA-256 hashes, expiring after 7 days; changing or resetting a password ends all other sign-ins |
| Guessing | 10 wrong passwords per account per 15 minutes; emailed codes are single-use, expire in 15 minutes and lock after 5 wrong tries; reset codes are 8 digits |
| Access | Every resume query is filtered by the owner's account; the backend refuses callers without `INTERNAL_API_KEY` |
| Uploads | 5 MB limit enforced before the body is read, PDF signature check, page limit, text capped at 60,000 characters, OCR pages capped in size |
| Abuse and cost | Per-user hourly limits on every paid action, plus daily ceilings on AI calls and job searches |
| Output | All resume, AI and job-listing text is escaped before it is shown; only http(s) links from listings are clickable |
| Privacy | No resume text, email addresses or passwords in logs or error reports; users can export and delete their data |
| Exposure | API docs off by default, minimal `/health`, security headers, containers run as a non-root user, secrets excluded from images |

`backend/tests/test_security.py` holds a test for each of these that can be tested.

## Known limits

- The sign-in cookie is readable by scripts on the page (Streamlit cannot set an HttpOnly cookie). Serve the site over HTTPS only.
- Rate limits and daily ceilings are kept in memory: they reset on restart and assume one backend instance.
- Pillow, pulled in by Streamlit and the OCR packages, has open advisories fixed only in a release that needs a newer Python. The app never opens image files with it.
- Resume text is stored unencrypted in the database; use a database provider that encrypts at rest.
- AI output can be steered by text inside a resume or job description. It is always shown as plain text for the user to review.

## Before going live

1. Rotate any API key that was ever committed, pasted in a chat or shared.
2. Set `INTERNAL_API_KEY` on both services and confirm `<backend>/auth/config` answers 403 from a browser.
3. Configure SMTP so accounts must confirm their email.
4. Serve both services over HTTPS.
5. Run `pip-audit -r backend/requirements.txt` and `python -m pytest` in `backend/`.
