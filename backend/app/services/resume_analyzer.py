"""
Resume analysis and ATS-readiness scoring.

The ATS score is a rule-based estimate built from the checks below. Real
applicant tracking systems differ, so treat it as a guide, not a guarantee.
"""

import json
import re
from collections import Counter
from typing import Dict, List, Optional

import logging

from app import config
from app.core.ml_engine import extract_skills_from_text

logger = logging.getLogger(__name__)

ACTION_VERBS = {
    "achieved", "analyzed", "architected", "automated", "built", "collaborated",
    "conducted", "contributed", "created", "debugged", "delivered", "deployed",
    "designed", "developed", "drove", "engineered", "enhanced", "established",
    "evaluated", "implemented", "improved", "increased", "integrated", "launched",
    "led", "maintained", "managed", "mentored", "migrated", "optimized",
    "organized", "performed", "published", "reduced", "refactored", "researched",
    "resolved", "shipped", "streamlined", "tested", "trained", "wrote",
}

WEAK_PHRASES = [
    "responsible for", "worked on", "helped with", "duties included",
    "hard working", "hardworking", "team player", "go-getter", "detail oriented",
    "detail-oriented", "self motivated", "self-motivated", "quick learner",
    "references available",
]

SECTION_PATTERNS = {
    "Education": r"\b(education|academic background|academics|qualifications?)\b",
    "Experience": r"\b(experience|internships?|employment|work history)\b",
    "Projects": r"\b(projects?)\b",
    "Skills": r"\b(skills|technical skills|technologies|tech stack)\b",
    "Summary": r"\b(summary|objective|profile|about me)\b",
    "Achievements": r"\b(achievements?|awards?|certifications?|honou?rs|publications?)\b",
}
REQUIRED_SECTIONS = ["Education", "Experience", "Projects", "Skills"]

STOPWORDS = set("""
a about above after again all also am an and any are as at be because been before being below
between both but by can could did do does doing down during each few for from further had has
have having he her here hers him his how i if in into is it its just me more most my no nor not
of off on once only or other our out over own same she should so some such than that the their
them then there these they this those through to too under until up very was we were what when
where which while who whom why will with you your yours etc eg ie
ability able across including include includes within using use used work working role team
teams strong good excellent plus preferred required requirements responsibilities candidate
candidates looking join opportunity company intern internship interns job position apply must
well new years year months month experience knowledge understanding skills skill
need needs want wants seeking seek hiring hire like would may per day days based
""".split())

MONTHS = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"


def _check(label: str, passed: bool, detail: str, fix: str = "") -> Dict:
    return {"label": label, "passed": bool(passed), "detail": detail, "fix": "" if passed else fix}


def _category(name: str, earned: float, maximum: int, checks: List[Dict]) -> Dict:
    earned = max(0, min(maximum, round(earned)))
    return {"name": name, "score": earned, "max": maximum, "checks": checks}


def extract_contact(raw_text: str) -> Dict:
    email = re.search(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,190}\.[\w.-]{2,60}", raw_text)
    phone = re.search(r"(\+?\d[\d\s().-]{8,14}\d)", raw_text)
    linkedin = re.search(r"linkedin\.com/[\w\-/%]+", raw_text, re.I)
    github = re.search(r"github\.com/[\w\-]+", raw_text, re.I)

    name = ""
    for line in raw_text.splitlines()[:6]:
        candidate = line.strip()
        words = candidate.split()
        if 2 <= len(words) <= 4 and all(re.fullmatch(r"[A-Za-z.'-]+", w) for w in words):
            name = candidate.title() if candidate.isupper() else candidate
            break

    return {
        "name": name,
        "email": email.group(0) if email else "",
        "phone": phone.group(1).strip() if phone else "",
        "linkedin": linkedin.group(0) if linkedin else "",
        "github": github.group(0) if github else "",
    }


def analyze_resume(raw_text: str, page_count: int = 1, scanned: bool = False) -> Dict:
    """Score a resume for ATS readiness and return every check behind the score."""
    text = raw_text or ""
    lower = text.lower()
    words = re.findall(r"[A-Za-z][A-Za-z+#./'-]*", text)
    word_count = len(words)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    contact = extract_contact(text)
    skills = extract_skills_from_text(text)

    # 1. Contact details (10)
    contact_checks = [
        _check("Email address", contact["email"], contact["email"] or "No email address found.",
               "Add a professional email address at the top of the resume."),
        _check("Phone number", contact["phone"], contact["phone"] or "No phone number found.",
               "Add a phone number with country code, for example +91."),
        _check("LinkedIn profile", contact["linkedin"], contact["linkedin"] or "No LinkedIn link found.",
               "Add your LinkedIn URL as plain text so it survives parsing."),
        _check("GitHub or portfolio", contact["github"] or re.search(r"\b(portfolio|behance|kaggle|leetcode)\b", lower),
               contact["github"] or "Portfolio link found." if (contact["github"] or re.search(r"\b(portfolio|behance|kaggle|leetcode)\b", lower)) else "No GitHub or portfolio link found.",
               "Link a GitHub or portfolio so recruiters can see your work."),
    ]
    contact_score = 3 * bool(contact["email"]) + 3 * bool(contact["phone"]) + 2 * bool(contact["linkedin"]) \
        + 2 * contact_checks[3]["passed"]

    # 2. Sections (20)
    found_sections = {name: bool(re.search(pattern, lower)) for name, pattern in SECTION_PATTERNS.items()}
    section_checks = []
    for name in REQUIRED_SECTIONS:
        section_checks.append(_check(
            f"{name} section", found_sections[name],
            f"{name} section found." if found_sections[name] else f"No {name.lower()} section detected.",
            f"Add a clearly labelled \"{name}\" heading. ATS software looks for standard headings.",
        ))
    section_checks.append(_check(
        "Summary or objective", found_sections["Summary"],
        "Summary found." if found_sections["Summary"] else "No summary or objective detected.",
        "Add a two-line summary naming the role you want and your strongest skills.",
    ))
    section_checks.append(_check(
        "Achievements or certifications", found_sections["Achievements"],
        "Found." if found_sections["Achievements"] else "No achievements, awards or certifications section detected.",
        "List certifications, hackathon results or awards if you have any.",
    ))
    section_score = sum(4 for name in REQUIRED_SECTIONS if found_sections[name]) \
        + 2 * found_sections["Summary"] + 2 * found_sections["Achievements"]

    # 3. Skills and keywords (20)
    skill_count = len(skills)
    skills_checks = [
        _check("Technical skills listed", skill_count >= 8,
               f"{skill_count} recognised technical skills.",
               "Aim for at least 8 to 12 specific tools, languages and frameworks."),
        _check("Skills backed by projects or experience",
               found_sections["Projects"] or found_sections["Experience"],
               "Skills appear alongside projects or experience." if (found_sections["Projects"] or found_sections["Experience"])
               else "Skills are listed without projects or experience to support them.",
               "Mention each key skill inside a project or experience bullet, not only in a list."),
    ]
    skills_score = min(16, skill_count * 1.6) + 4 * skills_checks[1]["passed"]

    # 4. Impact (20)
    bullet_lines = [ln for ln in lines if re.match(r"^[\u2022\u25cf\u25aa\u2023\-\*\u2013o]\s+", ln)]
    content_lines = bullet_lines if len(bullet_lines) >= 4 else [ln for ln in lines if len(ln.split()) >= 6]
    verb_hits = Counter(w.lower() for w in words if w.lower() in ACTION_VERBS)
    verb_total = sum(verb_hits.values())
    metric_lines = [ln for ln in content_lines if re.search(
        r"\d+(\.\d+)?\s?(%|x\b|k\b|\+|ms\b|users?\b|customers?\b|requests?\b|hours?\b|days?\b)|[\u20b9$]\s?\d", ln, re.I)]
    metric_ratio = len(metric_lines) / len(content_lines) if content_lines else 0
    weak_found = [p for p in WEAK_PHRASES if p in lower]
    pronouns = len(re.findall(r"\b(i|my|me)\b", lower))
    impact_checks = [
        _check("Action verbs", verb_total >= 8,
               f"{verb_total} strong action verbs" + (f" (most used: {', '.join(v for v, _ in verb_hits.most_common(3))})." if verb_hits else "."),
               "Start each bullet with a verb such as built, designed, optimized or deployed."),
        _check("Measurable results", len(metric_lines) >= 3,
               f"{len(metric_lines)} lines include a number or metric.",
               "Quantify results: users served, accuracy gained, time saved, dataset size."),
        _check("No filler phrases", not weak_found,
               "No vague filler phrases found." if not weak_found else "Found: " + ", ".join(weak_found[:4]) + ".",
               "Replace vague phrases with what you actually did and what came of it."),
        _check("No first-person pronouns", pronouns <= 2,
               f"{pronouns} uses of I, my or me.",
               "Drop I, my and me. Resume bullets read better without them."),
    ]
    impact_score = min(8, verb_total) + min(8, len(metric_lines) * 2 + (2 if metric_ratio >= 0.3 else 0)) \
        + 2 * (not weak_found) + 2 * (pronouns <= 2)

    # 5. Length and structure (15)
    good_length = 300 <= word_count <= 800
    avg_bullet = (sum(len(b.split()) for b in bullet_lines) / len(bullet_lines)) if bullet_lines else 0
    length_checks = [
        _check("Word count", good_length, f"{word_count} words.",
               "Aim for 300 to 800 words. " + ("Add project and experience detail." if word_count < 300 else "Cut older or less relevant items.")),
        _check("Page count", page_count <= 2, f"{page_count} page{'s' if page_count != 1 else ''}.",
               "Keep a student or early-career resume to one page, two at most."),
        _check("Bullet points", len(bullet_lines) >= 6, f"{len(bullet_lines)} bullet points detected.",
               "Use bullet points for experience and projects instead of paragraphs."),
        _check("Bullet length", not bullet_lines or 8 <= avg_bullet <= 30,
               f"Average bullet is {avg_bullet:.0f} words." if bullet_lines else "No bullets to measure.",
               "Keep bullets to one or two lines, roughly 10 to 25 words each."),
    ]
    length_score = (5 if good_length else 2 if 200 <= word_count <= 1000 else 0) + 3 * (page_count <= 2) \
        + (4 if len(bullet_lines) >= 6 else 2 if len(bullet_lines) >= 3 else 0) + 3 * length_checks[3]["passed"]

    # 6. Parseability (15)
    chars_per_page = len(text) / max(page_count, 1)
    odd_chars = len(re.findall(r"[^\x00-\x7F\u2022\u2013\u2014\u2018\u2019\u201c\u201d\u20b9\u25cf\u25aa]", text))
    odd_ratio = odd_chars / max(len(text), 1)
    has_dates = bool(re.search(rf"\b{MONTHS}\.?\s+(19|20)\d{{2}}\b|\b(19|20)\d{{2}}\s*[-\u2013]\s*((19|20)\d{{2}}|present|current)\b", lower))
    parse_checks = [
        _check("Text can be extracted", chars_per_page >= 600 and not scanned,
               "This PDF is a scan or image. We read it with OCR, but most ATS software will see an empty page."
               if scanned else f"About {chars_per_page:.0f} characters of text per page.",
               "Export the resume from Word, Google Docs or Overleaf as a text PDF instead of scanning or photographing it."
               if scanned else "The file looks image-based or mostly graphics. Export it from Word or Google Docs as a text PDF."),
        _check("Standard characters", odd_ratio < 0.02,
               "No unusual symbols or icons in the text." if odd_ratio < 0.02 else f"{odd_chars} unusual symbols or icon characters found.",
               "Remove icons, emoji and decorative symbols. Many ATS parsers turn them into garbage."),
        _check("Dates on experience and education", has_dates,
               "Dates found." if has_dates else "No clear date ranges found.",
               "Give each role and degree a date range such as Jun 2025 - Aug 2025."),
        _check("Email readable as text", bool(contact["email"]),
               "Contact details are readable as text." if contact["email"] else "Contact details could not be read as text.",
               "Keep contact details in the body text, not in a header, footer or image."),
    ]
    parse_score = 6 * (chars_per_page >= 600 and not scanned) + 3 * (odd_ratio < 0.02) + 3 * has_dates + 3 * bool(contact["email"])
    if scanned:
        parse_score = min(parse_score, 3)

    categories = [
        _category("Contact details", contact_score, 10, contact_checks),
        _category("Sections", section_score, 20, section_checks),
        _category("Skills and keywords", skills_score, 20, skills_checks),
        _category("Impact", impact_score, 20, impact_checks),
        _category("Length and structure", length_score, 15, length_checks),
        _category("Parseability", parse_score, 15, parse_checks),
    ]
    total = sum(c["score"] for c in categories)
    # A resume with very little on it cannot be strong, however tidy it is.
    if word_count < 150:
        total = min(total, 59)
    elif word_count < 250:
        total = min(total, 79)
    # Real ATS software cannot read a scanned page at all.
    if scanned:
        total = min(total, 49)
    if total >= 80:
        verdict = "Strong"
    elif total >= 60:
        verdict = "Good, with gaps"
    elif total >= 40:
        verdict = "Needs work"
    else:
        verdict = "Likely to be filtered out"

    fixes = []
    for category in sorted(categories, key=lambda c: c["score"] / c["max"]):
        for check in category["checks"]:
            if not check["passed"]:
                fixes.append({"area": category["name"], "issue": check["label"], "fix": check["fix"]})

    return {
        "ats_score": total,
        "scanned": scanned,
        "verdict": verdict,
        "categories": categories,
        "top_fixes": fixes[:6],
        "contact": contact,
        "skills": skills,
        "stats": {
            "word_count": word_count,
            "page_count": page_count,
            "bullet_count": len(bullet_lines),
            "action_verbs": verb_total,
            "metric_lines": len(metric_lines),
        },
    }


def _keywords(text: str, limit: int = 25) -> List[str]:
    tokens = re.findall(r"[a-zA-Z][a-zA-Z+#.]{1,}", text.lower())
    tokens = [t.strip(".") for t in tokens]
    counts = Counter(t for t in tokens if t not in STOPWORDS and len(t) > 2)
    return [word for word, _ in counts.most_common(limit)]


def _stem(word: str) -> str:
    """Crude stem so 'deployment' matches 'deployed' and 'testing' matches 'tests'."""
    for suffix in ("ments", "ment", "ings", "ing", "tion", "ions", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def match_job_description(raw_text: str, job_description: str) -> Dict:
    """Compare a resume with a job description and report keyword coverage."""
    resume_lower = (raw_text or "").lower()
    jd_skills = [s for s in extract_skills_from_text(job_description)]
    resume_skills = {s.lower() for s in extract_skills_from_text(raw_text or "")}
    matched_skills = [s for s in jd_skills if s.lower() in resume_skills]
    missing_skills = [s for s in jd_skills if s.lower() not in resume_skills]

    skill_words = {w for s in jd_skills for w in s.lower().split()}
    keywords = [k for k in _keywords(job_description)
                if not any(k.startswith(w) or w.startswith(k) for w in skill_words)]
    matched_keywords = [k for k in keywords if re.search(rf"\b{re.escape(_stem(k))}", resume_lower)]
    missing_keywords = [k for k in keywords if k not in matched_keywords]

    skill_part = len(matched_skills) / len(jd_skills) if jd_skills else None
    keyword_part = len(matched_keywords) / len(keywords) if keywords else None
    if skill_part is not None and keyword_part is not None:
        score = 0.65 * skill_part + 0.35 * keyword_part
    else:
        score = skill_part if skill_part is not None else (keyword_part or 0)

    return {
        "match_score": round(score * 100),
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "matched_keywords": matched_keywords[:15],
        "missing_keywords": missing_keywords[:15],
    }


REVIEW_PROMPT = """You are a senior technical recruiter in India reviewing a student's resume for internship applications.
Return ONLY a JSON object with these keys:
- "summary": 2-3 sentences on how this resume reads to a recruiter. Be specific and honest.
- "strengths": 3 to 5 short strings, each naming something concrete from the resume.
- "improvements": 3 to 5 objects {"issue": str, "fix": str}, ordered by how much they would help.
- "rewrites": up to 3 objects {"before": str, "after": str}. "before" must be a line copied from the resume; "after" is a stronger version. Never invent numbers: use a placeholder like [X%] where a metric is needed.
- "suggested_roles": 3 to 5 internship role titles this resume fits best.
Base everything on the resume text only. Do not invent experience."""


def _llm_json(system_prompt: str, raw_text: str, required_key: str) -> Optional[Dict]:
    """Ask the LLM for a JSON object. Returns None if it is unavailable or keeps failing."""
    from app.services.chatbot import allowed, groq_client

    if not groq_client or not raw_text or len(raw_text) < 200:
        return None
    # JSON mode occasionally rejects a valid-looking answer, so fall back to plain text and parse it.
    for json_mode in (True, False, False):
        if not allowed():
            return None
        try:
            completion = groq_client.chat.completions.create(
                model=config.GROQ_MODEL,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": raw_text[:9000]},
                ],
                temperature=0.3,
                max_tokens=4000,
                **({"response_format": {"type": "json_object"}} if json_mode else {}),
            )
            content = completion.choices[0].message.content or ""
            found = re.search(r"\{.*\}", content, re.S)
            data = json.loads(found.group(0) if found else content)
            if isinstance(data, dict) and data.get(required_key):
                return data
        except Exception as e:
            logger.warning("LLM JSON error (json_mode=%s): %s", json_mode, str(e)[:300])
    return None


STRUCTURE_PROMPT = """Convert this resume text into structured data for a resume builder.
Return ONLY a JSON object with these keys (use "" or [] when something is absent):
- "name", "email", "phone", "location", "linkedin", "github", "website": strings
- "summary": string
- "education": list of {"school", "degree", "dates", "grade", "details"}
- "experience": list of {"role", "company", "dates", "location", "bullets": [strings]}
- "projects": list of {"name", "tech", "link", "bullets": [strings]}
- "skills": list of strings, each like "Languages: Python, Java" (group the skills sensibly)
- "achievements": list of strings
Copy the resume's own wording. Do not add, embellish or invent anything."""


def structure_resume(raw_text: str) -> Optional[Dict]:
    """Split a resume into the fields the LaTeX builder needs."""
    data = _llm_json(STRUCTURE_PROMPT, raw_text, "name")
    if not data:
        return None

    def text(value):
        return "\n".join(str(v) for v in value) if isinstance(value, list) else str(value or "")

    def rows(key, fields):
        result = []
        for item in data.get(key) or []:
            if isinstance(item, dict):
                result.append({field: text(item.get(field)) for field in fields})
        return result[:5]

    return {
        **{key: text(data.get(key)) for key in ["name", "email", "phone", "location", "linkedin", "github", "website", "summary"]},
        "education": rows("education", ["school", "degree", "dates", "grade", "details"]),
        "experience": rows("experience", ["role", "company", "dates", "location", "bullets"]),
        "projects": rows("projects", ["name", "tech", "link", "bullets"]),
        "skills": text(data.get("skills")),
        "achievements": text(data.get("achievements")),
    }


def ai_review(raw_text: str) -> Optional[Dict]:
    """Ask the LLM for a recruiter-style written review. Returns None if unavailable."""
    data = _llm_json(REVIEW_PROMPT, raw_text, "summary")
    if not data:
        return None

    return {
        "summary": str(data.get("summary", "")),
        "strengths": [str(s) for s in data.get("strengths", []) if s][:5],
        "improvements": [
            {"issue": str(i.get("issue", "")), "fix": str(i.get("fix", ""))}
            for i in data.get("improvements", []) if isinstance(i, dict)
        ][:5],
        "rewrites": [
            {"before": str(r.get("before", "")), "after": str(r.get("after", ""))}
            for r in data.get("rewrites", []) if isinstance(r, dict)
        ][:3],
        "suggested_roles": [str(r) for r in data.get("suggested_roles", []) if r][:5],
    }
