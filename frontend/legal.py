"""Privacy policy and terms shown in the app.

These describe what the code actually does. They are a starting draft, not legal advice:
have them reviewed, and set CONTACT_EMAIL and OPERATOR_NAME for the frontend before launch.
"""

import os

CONTACT = os.getenv("CONTACT_EMAIL", "").strip()
OPERATOR = os.getenv("OPERATOR_NAME", "").strip() or "the operator of this site"
UPDATED = "31 December 2026"

_contact_line = f"Email {CONTACT}." if CONTACT else "Use the contact details published on this site."

PRIVACY = f"""
**Privacy policy** (last updated {UPDATED})

Job Saathi is run by {OPERATOR}. This explains what we keep about you and why.

**What we store**
- Your name, email address and a scrambled (hashed) form of your password. We never store the password itself.
- The text of each resume you check, its score and its written review. The PDF file itself is not kept.
- A record of when you signed in, so that sign-ins can expire.

**What we do not store**
- Advisor chats, cold emails and cover letters. They exist only in your open browser tab.

**Who else receives your data**
- **Groq**, our AI provider, receives resume text, advisor messages and the job descriptions you paste, in order to write reviews, answers, emails and cover letters.
- **Our job search provider (SerpAPI)** receives a search phrase built from one skill on your resume, such as "python internship". It receives nothing that identifies you.
- **Our email provider** receives your email address when we send you a confirmation or password reset code.
- **Our hosting and error-monitoring providers** process data on our behalf. Error reports are sent without resume text, passwords or email addresses.

We do not sell your data and we do not show advertising.

**Cookies**
One cookie keeps you signed in for up to 7 days. There are no tracking or advertising cookies.

**How long we keep it**
Until you delete it. Deleting your account removes your profile, sign-ins and every stored resume and report straight away.

**Your choices**
In the Account tab you can download everything we hold about you, change your password, and delete your account. {_contact_line}

**Security**
Passwords are hashed, sign-in tokens are stored only in hashed form, and access to each resume is limited to the account that uploaded it. No system is perfectly secure; tell us at once if you believe your account has been misused.

**Age**
Job Saathi is for people aged 18 or over.
"""

TERMS = f"""
**Terms of use** (last updated {UPDATED})

By creating an account you agree to these terms.

- **What the service is.** Job Saathi scores resumes against its own checks, writes suggestions using AI, helps build a resume, and lists internships found on the public web. It is guidance, not a guarantee of interviews or offers.
- **Scores and AI text are estimates.** The score is not produced by any employer's hiring software. AI-written reviews, emails and cover letters can be wrong: read and correct them before you use them.
- **Listings belong to others.** Internship listings come from third-party sites. We do not verify them. Never pay anyone for a job or an interview, and check an employer before sharing personal details.
- **Your content.** Upload only your own resume. You keep ownership of it and allow us to process it to provide the service.
- **Fair use.** Do not attack the service, try to reach other people's data, use it to generate spam or unlawful content, or automate requests beyond normal personal use. We may limit or close accounts that do.
- **Availability.** The service is provided as it is, without warranties, and may change or be unavailable at times. To the extent the law allows, {OPERATOR} is not liable for losses arising from its use.
- **Changes.** We may update these terms; the date above shows the latest version.

Questions: {_contact_line}
"""
