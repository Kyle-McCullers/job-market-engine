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
                # Try to extract institution name using a labeled element
                institution = ''
                try:
                    # Try common AOM patterns for institution name
                    for selector in [
                        'dt:has-text("Organization") + dd',
                        'dt:has-text("Institution") + dd',
                        'dt:has-text("Employer") + dd',
                        '.job-organization',
                        '.employer-name',
                        'h1',
                    ]:
                        el = page.query_selector(selector)
                        if el:
                            text = el.inner_text().strip()
                            if text and len(text) < 150:
                                institution = text
                                break
                except Exception:
                    pass
                posting['school_name'] = institution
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
        _, is_new = models.upsert_job_posting(db_path,
            school_id=school['id'],
            url=p['url'],
            source='aom',
            deadline=p.get('deadline'),
            salary_range=p.get('salary'),
            location_city=p.get('city') or school['city'],
            location_state=p.get('state') or school['state'])
        if is_new:
            inserted += 1
        else:
            skipped_dup += 1
    return {'inserted': inserted, 'skipped_unknown': skipped_unknown, 'skipped_dup': skipped_dup}
