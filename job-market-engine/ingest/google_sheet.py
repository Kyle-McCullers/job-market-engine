import csv
import io
import re
from datetime import datetime
from typing import Optional
import requests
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

# International schools elite enough to be worth a "strategic" application
# (apply to signal value on the US market even if Kyle wouldn't take the job).
ELITE_INTL_SUBSTRINGS = [
    'hec paris',
    'london business school',
    'insead',
    'oxford',          # incl. "Saïd Business School, Oxford"
    'judge',           # Cambridge Judge
    'cambridge judge',
    'iese',
    'rotman',          # University of Toronto Rotman (NOT Scarborough/Mississauga)
]
# Short tokens checked as standalone words to avoid false positives.
ELITE_INTL_WORDS = ['imd', 'lbs']
# UofT satellite campuses Kyle is NOT targeting (he wants Rotman only)
TORONTO_SATELLITES = ['scarborough', 'mississauga']


def _match_school(db_path: str, raw_name: str) -> Optional[dict]:
    """Try exact match, then override map (word-bounded), then substring search."""
    school = models.get_school_by_name(db_path, raw_name.strip())
    if school:
        return school
    lower = raw_name.lower().strip()
    for fragment, canonical in NAME_OVERRIDES.items():
        # Word-bounded match so "tuck" doesn't hit "Kentucky", "stern" doesn't
        # hit "Eastern", "ross" doesn't hit "Cross", etc.
        pattern = r'\b' + re.escape(fragment) + r'\b'
        if re.search(pattern, lower):
            return models.get_school_by_name(db_path, canonical)
    all_schools = models.get_all_schools(db_path)
    for s in all_schools:
        if lower == s['name'].lower():
            return s
    return None


def _parse_mdY(raw: str) -> Optional[str]:
    """Convert M/D/YYYY to YYYY-MM-DD, or return None."""
    raw = (raw or '').strip()
    if not raw:
        return None
    for fmt in ('%m/%d/%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(raw, fmt).strftime('%Y-%m-%d')
        except ValueError:
            pass
    return None


def _is_assistant_eligible(rank_str: str) -> bool:
    """Could this posting plausibly include an Assistant Professor TT slot?"""
    s = (rank_str or '').lower()
    if not s:
        return True  # blank rank → assume yes, let human decide
    if any(bad in s for bad in ('clinical', 'lecturer', 'dean', 'postdoc')):
        return False
    if 'teaching' in s and 'assistant' in s:  # "Assistant (Teaching)"
        return False
    if 'assistant' in s:
        return True
    if s.startswith('open'):  # "Open", "Open Rank"
        return True
    return False


def _is_elite_intl(university: str) -> bool:
    s = (university or '').lower()
    if not s:
        return False
    if any(sat in s for sat in TORONTO_SATELLITES):
        return False
    if any(sub in s for sub in ELITE_INTL_SUBSTRINGS):
        return True
    return any(re.search(rf'\b{w}\b', s) for w in ELITE_INTL_WORDS)


def auto_triage(rank_str: str, region: str, university: str) -> str:
    """Suggest an initial triage bucket based on Kyle's stated rules.

    Returns one of: 'skip', 'needs_decision', 'strategic'.
    """
    if not _is_assistant_eligible(rank_str):
        return 'skip'
    region_lower = (region or '').lower()
    if region_lower.startswith('us'):
        return 'needs_decision'
    if _is_elite_intl(university):
        return 'strategic'
    return 'skip'


def run(db_path: str, csv_url: str, sheet_url: str) -> dict:
    """Ingest the community jobs-wiki sheet.

    Every non-expired row with a University value is inserted. Rows with no
    fuzzy-match against the 60 target schools get school_id=NULL but still
    appear in the triage queue via raw_school_name.

    Columns from the Sheet:
      Q#, Post Date, University, Rank, Start Date, TT-NTT-PostDoc, Location,
      Region, Area, Salary, Teaching load, Due Date, Expired?, Link, ...
    """
    resp = requests.get(csv_url)
    resp.raise_for_status()
    resp.encoding = 'utf-8'  # Google CSV export is UTF-8; requests sometimes guesses wrong
    reader = csv.reader(io.StringIO(resp.text))
    rows = list(reader)
    # Row 0 = header, row 1 = warning text, row 2+ = data
    data_rows = rows[2:]

    inserted = updated = skipped_expired = skipped_malformed = 0
    seen_ids: list[int] = []  # posting IDs touched this sync (for removal detection)

    for row in data_rows:
        if len(row) < 14:
            row = row + [''] * (14 - len(row))
        university = (row[2] or '').strip()
        if not university:
            continue
        # Guardrail: sometimes a URL gets pasted into the University column
        # instead of a school name. Skip such rows — they'd otherwise round-trip
        # through the removal-detection every sync.
        if university.startswith('http') or '://' in university:
            skipped_malformed += 1
            continue
        if (row[12] or '').strip().lower() == 'yes':
            skipped_expired += 1
            continue

        post_date = _parse_mdY(row[1])
        rank_level = (row[3] or '').strip() or None
        location = (row[6] or '').strip()
        region = (row[7] or '').strip() or None
        area = (row[8] or '').strip() or None
        salary = (row[9] or '').strip() or None
        deadline = _parse_mdY(row[11])
        apply_link = (row[13] or '').strip() or None

        school = _match_school(db_path, university)
        city, state = None, None
        if ',' in location:
            parts = location.rsplit(',', 1)
            city, state = parts[0].strip(), parts[1].strip()
        elif school:
            city, state = school['city'], school['state']

        triage = auto_triage(rank_level or '', region or '', university)

        pid, is_new = models.upsert_job_posting(
            db_path,
            school_id=school['id'] if school else None,
            raw_school_name=university,
            url=sheet_url,
            apply_link=apply_link,
            source='jobs_wiki',
            post_date=post_date,
            deadline=deadline,
            salary_range=salary,
            location_city=city,
            location_state=state,
            rank_level=rank_level,
            area=area,
            region=region,
            triage_decision=triage,
        )
        seen_ids.append(pid)
        if is_new:
            inserted += 1
        else:
            updated += 1

    # Detect Sheet removals: any jobs_wiki row we DIDN'T see this pass is gone.
    # We keep the row (with any triage decision) but flag it so the UI can show it.
    removed = models.mark_missing_jobs_wiki_removed(db_path, seen_ids)

    return {
        'inserted': inserted,
        'updated': updated,
        'skipped_expired': skipped_expired,
        'skipped_malformed': skipped_malformed,
        'newly_removed': removed,
    }
