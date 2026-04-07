import requests
from bs4 import BeautifulSoup
import database
import models

KEYWORDS = [
    'assistant professor',
    'strategy',
    'entrepreneurship',
    'management',
    'organizational behavior',
    ' ob ',
]


def _page_has_job(text: str) -> bool:
    lower = text.lower()
    return any(kw in lower for kw in KEYWORDS)


def _fetch_html(url: str) -> str | None:
    try:
        resp = requests.get(url, timeout=15,
                            headers={'User-Agent': 'Mozilla/5.0 (academic research)'})
        resp.raise_for_status()
        return resp.text
    except Exception:
        return None


def run(db_path: str, website_config: dict) -> dict:
    """website_config: {school_name: url, ...}"""
    inserted = errors = 0
    for school_name, url in website_config.items():
        school = models.get_school_by_name(db_path, school_name)
        if not school:
            continue
        html = _fetch_html(url)
        if html is None:
            errors += 1
            continue
        soup = BeautifulSoup(html, 'html.parser')
        text = soup.get_text(separator=' ')
        if not _page_has_job(text):
            continue
        conn = database.get_conn(db_path)
        existing_count = conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
        conn.close()
        models.upsert_job_posting(db_path,
            school_id=school['id'],
            url=url,
            source='school_website',
            deadline=None,
            salary_range=None,
            location_city=school['city'],
            location_state=school['state'])
        conn = database.get_conn(db_path)
        new_count = conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
        conn.close()
        if new_count > existing_count:
            inserted += 1
    return {'inserted': inserted, 'errors': errors}
