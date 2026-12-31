"""
Live internship listings from Google Jobs, fetched through SerpAPI.

Results are cached per search query, so one person's resume never changes the
list another person sees. Ranking against a resume is done on copies.
"""

import logging
import re
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import requests

from app import config
from app.core.ml_engine import extract_skills_from_text
from app.services import rate_limit

logger = logging.getLogger(__name__)

DEFAULT_QUERY = "software internship"
SERPAPI_BASE = "https://serpapi.com/search"

# Skills worth searching for directly, most specific first.
QUERY_SKILLS = [
    "Machine Learning", "Data Science", "React", "Node.js", "Django", "FastAPI", "Flutter", "Android",
    "Java", "Python", "JavaScript", "SQL", "AWS", "Kotlin",
]

EMPTY_CACHE_SECONDS = 300  # a search that found nothing is not repeated (and paid for) straight away

_cache: Dict[str, Dict] = {}
_lock = threading.Lock()
_query_locks: Dict[str, threading.Lock] = {}


def _search(query: str) -> List[Dict]:
    """One SerpAPI Google Jobs search. Returns [] on any failure."""
    if not config.SERPAPI_KEY:
        logger.warning("SERPAPI_KEY is not set; no internships can be fetched.")
        return []
    if not rate_limit.spend("serpapi", config.SERPAPI_DAILY_LIMIT):
        logger.warning("Today's SerpAPI budget (%s searches) is used up.", config.SERPAPI_DAILY_LIMIT)
        return []
    try:
        response = requests.get(
            SERPAPI_BASE,
            params={"engine": "google_jobs", "q": query, "location": "India", "api_key": config.SERPAPI_KEY},
            timeout=20,
        )
        if response.status_code != 200:
            logger.warning("SerpAPI returned HTTP %s: %s", response.status_code, _no_key(response.text[:200]))
            return []
        return response.json().get("jobs_results", [])
    except Exception as error:
        # requests puts the full URL, key included, in its error text
        logger.warning("SerpAPI request failed: %s", _no_key(str(error))[:300])
        return []


def _no_key(text: str) -> str:
    text = re.sub(r"api_key=[^&\s'\"]+", "api_key=***", text)
    return text.replace(config.SERPAPI_KEY, "***") if config.SERPAPI_KEY else text


def _normalize(job: Dict, source: str) -> Optional[Dict]:
    title = (job.get("title") or "").strip()[:200]
    link = str(job.get("share_link") or job.get("link") or "").strip()
    if not title or not re.match(r"^https?://", link, re.I):
        return None  # only real web links are ever shown as a button
    salary = job.get("salary") or job.get("detected_extensions", {}).get("salary") or "Not specified"
    return {
        "title": title,
        "company": (job.get("company_name") or "").strip()[:200],
        "location": (job.get("location") or "India").strip()[:200],
        "salary": str(salary).strip()[:100],
        "description": (job.get("description") or "").strip()[:8000],
        "link": link,
        "deadline": (datetime.now() + timedelta(days=30)).isoformat(),
        "source": source,
        "skills": [],
    }


def build_query(resume_text: Optional[str]) -> str:
    """Pick a search query from the resume's skills."""
    if not resume_text:
        return DEFAULT_QUERY
    skills = set(extract_skills_from_text(resume_text))
    for skill in QUERY_SKILLS:
        if skill in skills:
            return f"{skill.lower()} internship"
    return DEFAULT_QUERY


def fetch_jobs(query: str) -> List[Dict]:
    """Listings for a query: from cache if fresh, otherwise two SerpAPI searches."""
    with _lock:
        cached = _fresh(query)
        query_lock = _query_locks.setdefault(query, threading.Lock())
    if cached is not None:
        return cached
    with query_lock:  # people asking for the same search at once share one fetch
        with _lock:
            cached = _fresh(query)
        if cached is not None:
            return cached
        return _fetch(query)


def _fresh(query: str) -> Optional[List[Dict]]:
    cached = _cache.get(query)
    if not cached:
        return None
    ttl = config.JOB_CACHE_MINUTES * 60 if cached["jobs"] else EMPTY_CACHE_SECONDS
    return cached["jobs"] if time.time() - cached["at"] < ttl else None


def _fetch(query: str) -> List[Dict]:
    started = time.time()
    jobs, seen = [], set()
    for search, source in [(query, "Google Jobs"), (f"{query} startup India", "Startups")]:
        for raw in _search(search)[:15]:
            job = _normalize(raw, source)
            if not job:
                continue
            key = (job["title"].lower(), job["company"].lower())
            if key not in seen:
                seen.add(key)
                jobs.append(job)
    logger.info("Fetched %d listings for '%s' in %.1fs", len(jobs), query, time.time() - started)

    with _lock:  # an empty result is kept too, for a few minutes only
        _cache[query] = {"at": time.time(), "jobs": jobs}
    return jobs


def rank_jobs(jobs: List[Dict], resume_text: str) -> List[Dict]:
    """Copies of the listings, ordered by how many resume skills each one mentions."""
    resume_skills = set(extract_skills_from_text(resume_text))
    ranked = []
    for job in jobs:
        job_text = f"{job.get('title', '')} {job.get('description', '')}"
        matched = [skill for skill in extract_skills_from_text(job_text) if skill in resume_skills]
        ranked.append({**job, "skills": matched, "relevance_score": len(matched)})
    ranked.sort(key=lambda job: job["relevance_score"], reverse=True)
    return ranked


def jobs_for_resume(resume_text: str) -> List[Dict]:
    return rank_jobs(fetch_jobs(build_query(resume_text)), resume_text)


def scrape_all_jobs(resume_text: str = None) -> List[Dict]:
    """Kept for older callers."""
    return jobs_for_resume(resume_text) if resume_text else fetch_jobs(DEFAULT_QUERY)


def clear_cache():
    with _lock:
        _cache.clear()
