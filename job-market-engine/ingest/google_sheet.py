import csv
import io
import requests
import database
import models

# Manual overrides for common name variations in the community spreadsheet
NAME_OVERRIDES = {
    "harvard": "Harvard Business School",
    "stanford": "Stanford Graduate School of Business",
    "wharton": "Wharton School (UPenn)",
    "mit sloan": "MIT Sloan School of Management",
    "booth": "Chicago Booth School of Business",
    "columbia": "Columbia Business School",
    "kellogg": "Northwestern Kellogg School of Management",
    "haas": "UC Berkeley Haas School of Business",
    "yale som": "Yale School of Management",
    "tuck": "Dartmouth Tuck School of Business",
    "fuqua": "Duke Fuqua School of Business",
    "ross": "Michigan Ross School of Business",
    "stern": "NYU Stern School of Business",
    "darden": "Virginia Darden School of Business",
    "johnson": "Cornell Johnson Graduate School",
    "anderson": "UCLA Anderson School of Management",
    "tepper": "CMU Tepper School of Business",
    "kenan-flagler": "UNC Kenan-Flagler Business School",
    "mccombs": "UT Austin McCombs School of Business",
    "marshall": "USC Marshall School of Business",
}


def _match_school(db_path: str, raw_name: str) -> dict | None:
    """Try exact match, then override map, then substring search."""
    school = models.get_school_by_name(db_path, raw_name.strip())
    if school:
        return school
    lower = raw_name.lower().strip()
    for fragment, canonical in NAME_OVERRIDES.items():
        if fragment in lower:
            return models.get_school_by_name(db_path, canonical)
    # substring: check if raw_name appears in any school name
    all_schools = models.get_all_schools(db_path)
    for s in all_schools:
        if lower in s['name'].lower() or s['name'].lower() in lower:
            return s
    return None


def run(db_path: str, sheet_csv_url: str) -> dict:
    resp = requests.get(sheet_csv_url)
    resp.raise_for_status()
    reader = csv.DictReader(io.StringIO(resp.text))
    inserted = skipped_unknown = skipped_dup = 0

    for row in reader:
        institution = row.get('Institution', '').strip()
        if not institution:
            continue
        school = _match_school(db_path, institution)
        if not school:
            skipped_unknown += 1
            continue
        deadline = row.get('Deadline', '').strip() or None
        salary = row.get('Salary', '').strip() or None
        url = row.get('URL', '').strip() or None
        city = row.get('City', '').strip() or school['city']
        state = row.get('State', '').strip() or school['state']

        # Check for duplicate before upserting (mirrors upsert dedup logic)
        conn = database.get_conn(db_path)
        if deadline:
            existing = conn.execute(
                "SELECT id FROM job_postings WHERE school_id=? AND deadline=?",
                (school['id'], deadline)
            ).fetchone()
        else:
            existing = conn.execute(
                "SELECT id FROM job_postings WHERE url=?", (url,)
            ).fetchone() if url else None
        conn.close()

        models.upsert_job_posting(db_path,
            school_id=school['id'], url=url, source='google_sheet',
            deadline=deadline, salary_range=salary,
            location_city=city, location_state=state)
        if existing:
            skipped_dup += 1
        else:
            inserted += 1

    return {'inserted': inserted, 'skipped_unknown': skipped_unknown, 'skipped_dup': skipped_dup}
