import database
import models
from ingest.google_sheet import _match_school  # reuse fuzzy matcher

AOM_LOGIN_URL = "https://aom.org/account/login"
AOM_JOBS_URL = "https://aom.org/careers/career-opportunities"


def _scrape_postings(username: str, password: str) -> list[dict]:
    """Login to AOM and scrape all current job postings."""
    from playwright.sync_api import sync_playwright
    postings = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        # Login
        page.goto(AOM_LOGIN_URL)
        page.fill('input[name="email"], input[type="email"]', username)
        page.fill('input[name="password"], input[type="password"]', password)
        page.click('button[type="submit"], input[type="submit"]')
        page.wait_for_load_state('networkidle')
        # Navigate to job listings
        page.goto(AOM_JOBS_URL)
        page.wait_for_load_state('networkidle')
        # Extract all job listing links
        links = page.query_selector_all('a[href*="/careers/"], a[href*="/job/"], .job-listing a')
        for link in links:
            href = link.get_attribute('href')
            if not href:
                continue
            if not href.startswith('http'):
                href = 'https://aom.org' + href
            title = link.inner_text().strip()
            postings.append({
                'school_name': '',
                'url': href,
                'title': title,
                'deadline': None,
                'salary': None,
                'city': None,
                'state': None,
            })
        # Visit each detail page for school name + deadline
        for posting in postings:
            try:
                page.goto(posting['url'])
                page.wait_for_load_state('networkidle')
                content = page.inner_text('body')
                lines = [l.strip() for l in content.split('\n') if l.strip()]
                posting['school_name'] = lines[0] if lines else ''
                for line in lines:
                    if 'deadline' in line.lower() or 'due' in line.lower():
                        posting['deadline'] = line
                        break
            except Exception:
                pass
        browser.close()
    return postings


def run(db_path: str, username: str, password: str) -> dict:
    postings = _scrape_postings(username, password)
    inserted = skipped_unknown = skipped_dup = 0
    for p in postings:
        school = _match_school(db_path, p['school_name'])
        if not school:
            skipped_unknown += 1
            continue
        conn = database.get_conn(db_path)
        existing_count = conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
        conn.close()
        models.upsert_job_posting(db_path,
            school_id=school['id'],
            url=p['url'],
            source='aom',
            deadline=p.get('deadline'),
            salary_range=p.get('salary'),
            location_city=p.get('city') or school['city'],
            location_state=p.get('state') or school['state'])
        conn = database.get_conn(db_path)
        new_count = conn.execute("SELECT COUNT(*) FROM job_postings").fetchone()[0]
        conn.close()
        if new_count > existing_count:
            inserted += 1
        else:
            skipped_dup += 1
    return {'inserted': inserted, 'skipped_unknown': skipped_unknown, 'skipped_dup': skipped_dup}
