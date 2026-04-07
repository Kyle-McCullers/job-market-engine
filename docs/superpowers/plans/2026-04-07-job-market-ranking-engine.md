# Job Market Ranking Engine — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local Flask web app that maintains a persistent, personalized ranking of 60 business schools and surfaces job postings sorted by that ranking as they appear from three automated sources.

**Architecture:** SQLite database holds all state (schools, criteria scores, job postings). Flask serves four views at `localhost:5050`. A daily sync script ingests postings from Google Sheet CSV, targeted school websites, and AOM. The ranking engine combines weighted criteria scoring with a server-side memoized merge sort for top-20 pairwise tune-up.

**Tech Stack:** Python 3.11+, Flask 3.x, SQLite3 (stdlib), requests, beautifulsoup4, playwright, python-dotenv, pytest, pytest-flask

---

## File Map

```
job-market-engine/
├── app.py                      # Flask app factory + all route registrations
├── database.py                 # Schema creation, DB connection factory
├── models.py                   # All DB read/write functions (no ORM)
├── ranking.py                  # Composite score math + pairwise merge-sort engine
├── sync.py                     # CLI entry point for daily ingestion
├── ingest/
│   ├── __init__.py
│   ├── google_sheet.py         # CSV fetch + parse + upsert
│   ├── school_websites.py      # requests/BeautifulSoup + Playwright scraping
│   └── aom.py                  # Playwright AOM login + scrape all postings
├── static/
│   └── app.js                  # Shared JS: fetch helpers, inline edit, pairwise UI
├── templates/
│   ├── base.html               # Nav shell (tab bar + shared dark styles)
│   ├── ranking.html            # Criteria grid + weight sliders + pairwise UI
│   ├── jobs.html               # Mode toggle + posting cards
│   ├── cities.html             # City toggle grid
│   └── tracker.html            # Status summary + detail table
├── seed/
│   └── schools.json            # 60 schools seed data
├── config.json                 # Sheet URL, school website URLs, port
├── .env.example                # AOM credentials template
├── seed.py                     # One-time DB init + school insert
├── requirements.txt
├── com.kylemccullers.jobmarket.plist
└── tests/
    ├── conftest.py             # Shared fixtures (in-memory DB, Flask test client)
    ├── test_models.py
    ├── test_ranking.py
    ├── test_ingest_sheet.py
    ├── test_ingest_websites.py
    └── test_routes.py
```

All DB operations go through `models.py`. No SQL outside that file. No ORM. The ranking algorithm lives entirely in `ranking.py` and has no Flask dependency.

---

## Task 1: Project scaffold

**Files:**
- Create: `job-market-engine/requirements.txt`
- Create: `job-market-engine/config.json`
- Create: `job-market-engine/.env.example`
- Create: `job-market-engine/ingest/__init__.py`

- [ ] **Step 1: Create the project directory and subdirectories**

```bash
cd "/Users/km-home/University of Michigan Dropbox/Kyle McCullers/Job Market Preparation/Ranking Tool"
mkdir -p job-market-engine/ingest job-market-engine/static job-market-engine/templates job-market-engine/seed job-market-engine/tests
touch job-market-engine/ingest/__init__.py
```

- [ ] **Step 2: Write requirements.txt**

```
flask>=3.0
requests>=2.31
beautifulsoup4>=4.12
playwright>=1.40
python-dotenv>=1.0
pytest>=8.0
pytest-flask>=1.3
```

Save to `job-market-engine/requirements.txt`.

- [ ] **Step 3: Write config.json**

```json
{
  "port": 5050,
  "db_path": "~/Dropbox/job-market/rankings.db",
  "google_sheet_csv_url": "https://docs.google.com/spreadsheets/d/14NRJYdqDCN3GgjkbKri2dVjBAghGa3QoiYIl2Y1pLDk/export?format=csv&gid=0",
  "school_websites": {}
}
```

Save to `job-market-engine/config.json`. The `school_websites` dict will be populated in Task 13 with `{"School Name": "https://...hiring-page..."}` entries for all 60 schools.

- [ ] **Step 4: Write .env.example**

```
AOM_USERNAME=your_aom_email@example.com
AOM_PASSWORD=your_aom_password
```

Save to `job-market-engine/.env.example`.

- [ ] **Step 5: Install dependencies**

```bash
cd job-market-engine
pip install -r requirements.txt
playwright install chromium
```

Expected: all packages install without error.

- [ ] **Step 6: Commit**

```bash
git add job-market-engine/
git commit -m "feat: project scaffold for job market ranking engine"
```

---

## Task 2: Database schema

**Files:**
- Create: `job-market-engine/database.py`
- Create: `job-market-engine/tests/conftest.py`
- Create: `job-market-engine/tests/test_models.py` (schema test only)

- [ ] **Step 1: Write the failing test**

Create `job-market-engine/tests/conftest.py`:
```python
import sqlite3
import pytest
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

@pytest.fixture
def db(tmp_path):
    """In-memory SQLite DB for tests."""
    import database
    db_path = str(tmp_path / "test.db")
    database.init_db(db_path)
    return db_path
```

Create `job-market-engine/tests/test_models.py` with just the schema test:
```python
import sqlite3

def test_schema_creates_all_tables(db):
    conn = sqlite3.connect(db)
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()}
    conn.close()
    assert tables == {
        'schools', 'school_criteria', 'criteria_weights',
        'job_postings', 'pairwise_sessions', 'pairwise_comparisons'
    }
```

- [ ] **Step 2: Run test to verify it fails**

```bash
cd job-market-engine
pytest tests/test_models.py::test_schema_creates_all_tables -v
```

Expected: `FAILED` — `ModuleNotFoundError: No module named 'database'`

- [ ] **Step 3: Implement database.py**

```python
import sqlite3
import os

def get_conn(db_path: str) -> sqlite3.Connection:
    db_path = os.path.expanduser(db_path)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db(db_path: str) -> None:
    conn = get_conn(db_path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS schools (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL,
            state TEXT NOT NULL,
            tier TEXT NOT NULL,
            region TEXT NOT NULL,
            carnegie_class TEXT,
            rank INTEGER,
            composite_score REAL DEFAULT 0.0,
            city_excluded INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS school_criteria (
            school_id INTEGER PRIMARY KEY REFERENCES schools(id),
            research_prestige INTEGER DEFAULT 5,
            geo_desirability INTEGER DEFAULT 5,
            salary_col INTEGER DEFAULT 5,
            teaching_load INTEGER DEFAULT 5,
            phd_quality INTEGER DEFAULT 5
        );

        CREATE TABLE IF NOT EXISTS criteria_weights (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            research_prestige REAL DEFAULT 0.40,
            geo_desirability REAL DEFAULT 0.25,
            salary_col REAL DEFAULT 0.15,
            teaching_load REAL DEFAULT 0.10,
            phd_quality REAL DEFAULT 0.10
        );

        INSERT OR IGNORE INTO criteria_weights (id) VALUES (1);

        CREATE TABLE IF NOT EXISTS job_postings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL REFERENCES schools(id),
            url TEXT,
            source TEXT NOT NULL,
            deadline TEXT,
            salary_range TEXT,
            location_city TEXT,
            location_state TEXT,
            status TEXT DEFAULT 'watching',
            notes TEXT DEFAULT '',
            first_seen TEXT DEFAULT (date('now'))
        );

        CREATE TABLE IF NOT EXISTS pairwise_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_ids TEXT NOT NULL,
            status TEXT DEFAULT 'active',
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS pairwise_comparisons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL REFERENCES pairwise_sessions(id),
            a_id INTEGER NOT NULL,
            b_id INTEGER NOT NULL,
            winner_id INTEGER NOT NULL,
            UNIQUE(session_id, a_id, b_id)
        );
    """)
    conn.commit()
    conn.close()
```

Save to `job-market-engine/database.py`.

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_models.py::test_schema_creates_all_tables -v
```

Expected: `PASSED`

- [ ] **Step 5: Commit**

```bash
git add database.py tests/conftest.py tests/test_models.py
git commit -m "feat: database schema with all six tables"
```

---

## Task 3: Seed data

**Files:**
- Create: `job-market-engine/seed/schools.json`
- Create: `job-market-engine/seed.py`
- Modify: `job-market-engine/tests/test_models.py` (add seed test)

- [ ] **Step 1: Write the failing seed test**

Add to `tests/test_models.py`:
```python
import seed as seed_module

def test_seed_inserts_60_schools(db):
    seed_module.run(db)
    import models
    schools = models.get_all_schools(db)
    assert len(schools) == 60

def test_seed_inserts_criteria_rows(db):
    seed_module.run(db)
    import models
    schools = models.get_all_schools(db)
    # Every school must have a criteria row
    import sqlite3
    conn = sqlite3.connect(db)
    count = conn.execute("SELECT COUNT(*) FROM school_criteria").fetchone()[0]
    conn.close()
    assert count == 60

def test_seed_is_idempotent(db):
    import seed as seed_module
    seed_module.run(db)
    seed_module.run(db)  # second run must not raise or duplicate
    import models
    assert len(models.get_all_schools(db)) == 60
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_models.py -k "seed" -v
```

Expected: `FAILED` — `ModuleNotFoundError: No module named 'seed'`

- [ ] **Step 3: Write seed/schools.json**

```json
[
  {"name": "Harvard Business School", "city": "Boston", "state": "MA", "tier": "elite", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Stanford Graduate School of Business", "city": "Stanford", "state": "CA", "tier": "elite", "region": "west", "carnegie_class": "R1"},
  {"name": "Wharton School (UPenn)", "city": "Philadelphia", "state": "PA", "tier": "elite", "region": "northeast", "carnegie_class": "R1"},
  {"name": "MIT Sloan School of Management", "city": "Cambridge", "state": "MA", "tier": "elite", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Chicago Booth School of Business", "city": "Chicago", "state": "IL", "tier": "elite", "region": "midwest", "carnegie_class": "R1"},
  {"name": "Columbia Business School", "city": "New York", "state": "NY", "tier": "elite", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Northwestern Kellogg School of Management", "city": "Evanston", "state": "IL", "tier": "elite", "region": "midwest", "carnegie_class": "R1"},
  {"name": "UC Berkeley Haas School of Business", "city": "Berkeley", "state": "CA", "tier": "top", "region": "west", "carnegie_class": "R1"},
  {"name": "Yale School of Management", "city": "New Haven", "state": "CT", "tier": "top", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Dartmouth Tuck School of Business", "city": "Hanover", "state": "NH", "tier": "top", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Duke Fuqua School of Business", "city": "Durham", "state": "NC", "tier": "top", "region": "south", "carnegie_class": "R1"},
  {"name": "Michigan Ross School of Business", "city": "Ann Arbor", "state": "MI", "tier": "top", "region": "midwest", "carnegie_class": "R1"},
  {"name": "NYU Stern School of Business", "city": "New York", "state": "NY", "tier": "top", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Virginia Darden School of Business", "city": "Charlottesville", "state": "VA", "tier": "top", "region": "south", "carnegie_class": "R1"},
  {"name": "Cornell Johnson Graduate School", "city": "Ithaca", "state": "NY", "tier": "top", "region": "northeast", "carnegie_class": "R1"},
  {"name": "UCLA Anderson School of Management", "city": "Los Angeles", "state": "CA", "tier": "top", "region": "west", "carnegie_class": "R1"},
  {"name": "CMU Tepper School of Business", "city": "Pittsburgh", "state": "PA", "tier": "top", "region": "northeast", "carnegie_class": "R1"},
  {"name": "UNC Kenan-Flagler Business School", "city": "Chapel Hill", "state": "NC", "tier": "top", "region": "south", "carnegie_class": "R1"},
  {"name": "UT Austin McCombs School of Business", "city": "Austin", "state": "TX", "tier": "top", "region": "south", "carnegie_class": "R1"},
  {"name": "USC Marshall School of Business", "city": "Los Angeles", "state": "CA", "tier": "top", "region": "west", "carnegie_class": "R1"},
  {"name": "Emory Goizueta Business School", "city": "Atlanta", "state": "GA", "tier": "strong", "region": "south", "carnegie_class": "R1"},
  {"name": "Indiana Kelley School of Business", "city": "Bloomington", "state": "IN", "tier": "strong", "region": "midwest", "carnegie_class": "R1"},
  {"name": "Washington University Olin Business School", "city": "St. Louis", "state": "MO", "tier": "strong", "region": "midwest", "carnegie_class": "R1"},
  {"name": "Georgetown McDonough School of Business", "city": "Washington", "state": "DC", "tier": "strong", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Rice Jones Graduate School of Business", "city": "Houston", "state": "TX", "tier": "strong", "region": "south", "carnegie_class": "R1"},
  {"name": "Vanderbilt Owen Graduate School", "city": "Nashville", "state": "TN", "tier": "strong", "region": "south", "carnegie_class": "R1"},
  {"name": "Georgia Tech Scheller College of Business", "city": "Atlanta", "state": "GA", "tier": "strong", "region": "south", "carnegie_class": "R1"},
  {"name": "Notre Dame Mendoza College of Business", "city": "Notre Dame", "state": "IN", "tier": "strong", "region": "midwest", "carnegie_class": "R1"},
  {"name": "BYU Marriott School of Business", "city": "Provo", "state": "UT", "tier": "strong", "region": "west", "carnegie_class": "R1"},
  {"name": "Ohio State Fisher College of Business", "city": "Columbus", "state": "OH", "tier": "strong", "region": "midwest", "carnegie_class": "R1"},
  {"name": "Penn State Smeal College of Business", "city": "University Park", "state": "PA", "tier": "strong", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Wisconsin School of Business", "city": "Madison", "state": "WI", "tier": "strong", "region": "midwest", "carnegie_class": "R1"},
  {"name": "Maryland Smith School of Business", "city": "College Park", "state": "MD", "tier": "strong", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Minnesota Carlson School of Management", "city": "Minneapolis", "state": "MN", "tier": "strong", "region": "midwest", "carnegie_class": "R1"},
  {"name": "Arizona State W.P. Carey School", "city": "Tempe", "state": "AZ", "tier": "strong", "region": "west", "carnegie_class": "R1"},
  {"name": "Texas A&M Mays Business School", "city": "College Station", "state": "TX", "tier": "solid", "region": "south", "carnegie_class": "R1"},
  {"name": "Purdue Krannert School of Management", "city": "West Lafayette", "state": "IN", "tier": "solid", "region": "midwest", "carnegie_class": "R1"},
  {"name": "Boston University Questrom School", "city": "Boston", "state": "MA", "tier": "solid", "region": "northeast", "carnegie_class": "R1"},
  {"name": "UC Irvine Paul Merage School", "city": "Irvine", "state": "CA", "tier": "solid", "region": "west", "carnegie_class": "R1"},
  {"name": "UC Davis Graduate School of Management", "city": "Davis", "state": "CA", "tier": "solid", "region": "west", "carnegie_class": "R1"},
  {"name": "Rochester Simon Business School", "city": "Rochester", "state": "NY", "tier": "solid", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Boston College Carroll School of Management", "city": "Chestnut Hill", "state": "MA", "tier": "solid", "region": "northeast", "carnegie_class": "R2"},
  {"name": "Michigan State Broad College of Business", "city": "East Lansing", "state": "MI", "tier": "solid", "region": "midwest", "carnegie_class": "R1"},
  {"name": "Florida Warrington College of Business", "city": "Gainesville", "state": "FL", "tier": "solid", "region": "south", "carnegie_class": "R1"},
  {"name": "SMU Cox School of Business", "city": "Dallas", "state": "TX", "tier": "solid", "region": "south", "carnegie_class": "R2"},
  {"name": "Wake Forest School of Business", "city": "Winston-Salem", "state": "NC", "tier": "solid", "region": "south", "carnegie_class": "R2"},
  {"name": "Pittsburgh Katz Graduate School", "city": "Pittsburgh", "state": "PA", "tier": "solid", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Temple Fox School of Business", "city": "Philadelphia", "state": "PA", "tier": "solid", "region": "northeast", "carnegie_class": "R2"},
  {"name": "Rutgers Business School", "city": "Newark", "state": "NJ", "tier": "solid", "region": "northeast", "carnegie_class": "R1"},
  {"name": "Babson F.W. Olin Graduate School", "city": "Wellesley", "state": "MA", "tier": "solid", "region": "northeast", "carnegie_class": "N/A"},
  {"name": "London Business School", "city": "London", "state": "UK", "tier": "elite", "region": "europe", "carnegie_class": "N/A"},
  {"name": "INSEAD", "city": "Fontainebleau", "state": "France", "tier": "elite", "region": "europe", "carnegie_class": "N/A"},
  {"name": "HEC Paris", "city": "Paris", "state": "France", "tier": "top", "region": "europe", "carnegie_class": "N/A"},
  {"name": "IE Business School", "city": "Madrid", "state": "Spain", "tier": "top", "region": "europe", "carnegie_class": "N/A"},
  {"name": "IESE Business School", "city": "Barcelona", "state": "Spain", "tier": "top", "region": "europe", "carnegie_class": "N/A"},
  {"name": "Cambridge Judge Business School", "city": "Cambridge", "state": "UK", "tier": "top", "region": "europe", "carnegie_class": "N/A"},
  {"name": "Oxford Said Business School", "city": "Oxford", "state": "UK", "tier": "top", "region": "europe", "carnegie_class": "N/A"},
  {"name": "IMD Business School", "city": "Lausanne", "state": "Switzerland", "tier": "top", "region": "europe", "carnegie_class": "N/A"},
  {"name": "ESADE Business School", "city": "Barcelona", "state": "Spain", "tier": "strong", "region": "europe", "carnegie_class": "N/A"},
  {"name": "Rotterdam School of Management", "city": "Rotterdam", "state": "Netherlands", "tier": "strong", "region": "europe", "carnegie_class": "N/A"}
]
```

Save to `job-market-engine/seed/schools.json`.

- [ ] **Step 4: Write seed.py**

```python
import json
import os
import database

SCHOOLS_FILE = os.path.join(os.path.dirname(__file__), 'seed', 'schools.json')

def run(db_path: str) -> None:
    database.init_db(db_path)
    conn = database.get_conn(db_path)
    with open(SCHOOLS_FILE) as f:
        schools = json.load(f)
    for s in schools:
        conn.execute("""
            INSERT OR IGNORE INTO schools (name, city, state, tier, region, carnegie_class)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (s['name'], s['city'], s['state'], s['tier'], s['region'],
              s.get('carnegie_class')))
    # Insert blank criteria rows for any school that doesn't have one yet
    conn.execute("""
        INSERT OR IGNORE INTO school_criteria (school_id)
        SELECT id FROM schools
        WHERE id NOT IN (SELECT school_id FROM school_criteria)
    """)
    conn.commit()
    conn.close()

if __name__ == '__main__':
    import json as _json
    config = _json.load(open('config.json'))
    db_path = os.path.expanduser(config['db_path'])
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    run(db_path)
    print(f"Seeded database at {db_path}")
```

Save to `job-market-engine/seed.py`.

- [ ] **Step 5: Run tests to verify they pass**

```bash
pytest tests/test_models.py -k "seed" -v
```

Expected: all three seed tests `PASSED`

- [ ] **Step 6: Commit**

```bash
git add seed/ seed.py tests/test_models.py
git commit -m "feat: seed data for 60 schools + seed script"
```

---

## Task 4: Models layer

**Files:**
- Create: `job-market-engine/models.py`
- Modify: `job-market-engine/tests/test_models.py` (add CRUD tests)

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_models.py`:

```python
import models

def test_get_all_schools_returns_dicts(db):
    import seed as seed_module
    seed_module.run(db)
    schools = models.get_all_schools(db)
    assert len(schools) == 60
    assert 'name' in schools[0]
    assert 'city' in schools[0]
    assert 'rank' in schools[0]

def test_get_school_by_name(db):
    import seed as seed_module
    seed_module.run(db)
    school = models.get_school_by_name(db, "Michigan Ross School of Business")
    assert school is not None
    assert school['city'] == 'Ann Arbor'

def test_update_criteria(db):
    import seed as seed_module
    seed_module.run(db)
    schools = models.get_all_schools(db)
    school_id = schools[0]['id']
    models.update_criteria(db, school_id, research_prestige=8, geo_desirability=7,
                           salary_col=6, teaching_load=9, phd_quality=7)
    criteria = models.get_criteria(db, school_id)
    assert criteria['research_prestige'] == 8
    assert criteria['teaching_load'] == 9

def test_get_set_criteria_weights(db):
    weights = models.get_criteria_weights(db)
    assert abs(weights['research_prestige'] - 0.40) < 0.001
    models.set_criteria_weights(db, research_prestige=0.50, geo_desirability=0.20,
                                salary_col=0.15, teaching_load=0.10, phd_quality=0.05)
    weights = models.get_criteria_weights(db)
    assert abs(weights['research_prestige'] - 0.50) < 0.001

def test_upsert_job_posting(db):
    import seed as seed_module
    seed_module.run(db)
    school = models.get_school_by_name(db, "Harvard Business School")
    posting_id = models.upsert_job_posting(db,
        school_id=school['id'],
        url="https://example.com/job/1",
        source="google_sheet",
        deadline="2025-11-01",
        salary_range="$220-260k",
        location_city="Boston",
        location_state="MA"
    )
    assert posting_id is not None
    # Upsert same posting again — should not create duplicate
    posting_id2 = models.upsert_job_posting(db,
        school_id=school['id'],
        url="https://example.com/job/1",
        source="aom",
        deadline="2025-11-01",
        salary_range="$220-260k",
        location_city="Boston",
        location_state="MA"
    )
    assert posting_id2 == posting_id
    postings = models.get_job_postings(db, mode='full')
    assert len(postings) == 1

def test_update_posting_status(db):
    import seed as seed_module
    seed_module.run(db)
    school = models.get_school_by_name(db, "Harvard Business School")
    pid = models.upsert_job_posting(db, school_id=school['id'],
        url="https://example.com/job/2", source="manual",
        deadline=None, salary_range=None, location_city=None, location_state=None)
    models.update_posting_status(db, pid, 'applying')
    postings = models.get_job_postings(db, mode='full')
    assert postings[0]['status'] == 'applying'

def test_toggle_city_exclusion(db):
    import seed as seed_module
    seed_module.run(db)
    models.set_city_excluded(db, "Boston", True)
    schools = models.get_all_schools(db)
    boston_schools = [s for s in schools if s['city'] == 'Boston']
    assert all(s['city_excluded'] for s in boston_schools)
    models.set_city_excluded(db, "Boston", False)
    schools = models.get_all_schools(db)
    boston_schools = [s for s in schools if s['city'] == 'Boston']
    assert not any(s['city_excluded'] for s in boston_schools)

def test_get_cities(db):
    import seed as seed_module
    seed_module.run(db)
    cities = models.get_cities(db)
    city_names = [c['city'] for c in cities]
    assert 'Boston' in city_names
    assert 'Ann Arbor' in city_names
    boston = next(c for c in cities if c['city'] == 'Boston')
    assert boston['school_count'] >= 3
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_models.py -k "not seed and not schema" -v
```

Expected: all `FAILED` — `ModuleNotFoundError: No module named 'models'`

- [ ] **Step 3: Implement models.py**

```python
import sqlite3
from typing import Optional
import database

VALID_STATUSES = ('watching', 'applying', 'submitted', 'interviewing', 'offer', 'rejected')

def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]

def _row(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None

# ── Schools ──────────────────────────────────────────────────────────────

def get_all_schools(db_path: str) -> list[dict]:
    conn = database.get_conn(db_path)
    rows = _rows(conn, "SELECT * FROM schools ORDER BY rank NULLS LAST, name")
    conn.close()
    return rows

def get_school(db_path: str, school_id: int) -> Optional[dict]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM schools WHERE id = ?", (school_id,))
    conn.close()
    return row

def get_school_by_name(db_path: str, name: str) -> Optional[dict]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM schools WHERE name = ?", (name,))
    conn.close()
    return row

def update_school_rank(db_path: str, school_id: int, rank: int, composite_score: float) -> None:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE schools SET rank=?, composite_score=? WHERE id=?",
                 (rank, composite_score, school_id))
    conn.commit()
    conn.close()

def set_city_excluded(db_path: str, city: str, excluded: bool) -> None:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE schools SET city_excluded=? WHERE city=?", (int(excluded), city))
    conn.commit()
    conn.close()

def get_cities(db_path: str) -> list[dict]:
    conn = database.get_conn(db_path)
    rows = _rows(conn, """
        SELECT city, MAX(state) as state, COUNT(*) as school_count,
               MAX(city_excluded) as excluded
        FROM schools
        GROUP BY city
        ORDER BY city
    """)
    conn.close()
    return rows

# ── Criteria ─────────────────────────────────────────────────────────────

def get_criteria(db_path: str, school_id: int) -> Optional[dict]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM school_criteria WHERE school_id=?", (school_id,))
    conn.close()
    return row

def update_criteria(db_path: str, school_id: int, *, research_prestige: int,
                    geo_desirability: int, salary_col: int,
                    teaching_load: int, phd_quality: int) -> None:
    conn = database.get_conn(db_path)
    conn.execute("""
        INSERT INTO school_criteria
            (school_id, research_prestige, geo_desirability, salary_col, teaching_load, phd_quality)
        VALUES (?,?,?,?,?,?)
        ON CONFLICT(school_id) DO UPDATE SET
            research_prestige=excluded.research_prestige,
            geo_desirability=excluded.geo_desirability,
            salary_col=excluded.salary_col,
            teaching_load=excluded.teaching_load,
            phd_quality=excluded.phd_quality
    """, (school_id, research_prestige, geo_desirability, salary_col, teaching_load, phd_quality))
    conn.commit()
    conn.close()

def get_criteria_weights(db_path: str) -> dict:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM criteria_weights WHERE id=1")
    conn.close()
    return row

def set_criteria_weights(db_path: str, *, research_prestige: float,
                         geo_desirability: float, salary_col: float,
                         teaching_load: float, phd_quality: float) -> None:
    conn = database.get_conn(db_path)
    conn.execute("""
        UPDATE criteria_weights SET
            research_prestige=?, geo_desirability=?, salary_col=?,
            teaching_load=?, phd_quality=?
        WHERE id=1
    """, (research_prestige, geo_desirability, salary_col, teaching_load, phd_quality))
    conn.commit()
    conn.close()

# ── Job Postings ──────────────────────────────────────────────────────────

def upsert_job_posting(db_path: str, *, school_id: int, url: Optional[str],
                       source: str, deadline: Optional[str],
                       salary_range: Optional[str],
                       location_city: Optional[str],
                       location_state: Optional[str]) -> int:
    """Insert posting if not duplicate. Returns posting id."""
    conn = database.get_conn(db_path)
    # Dedup: match on (school_id, deadline) if deadline present, else url
    if deadline:
        existing = _row(conn, """
            SELECT id FROM job_postings WHERE school_id=? AND deadline=?
        """, (school_id, deadline))
    else:
        existing = _row(conn, """
            SELECT id FROM job_postings WHERE url=?
        """, (url,)) if url else None

    if existing:
        pid = existing['id']
        # Update source to reflect multi-source detection
        conn.execute("""
            UPDATE job_postings SET source = source || ',' || ?
            WHERE id=? AND source NOT LIKE '%' || ? || '%'
        """, (source, pid, source))
        conn.commit()
        conn.close()
        return pid

    cur = conn.execute("""
        INSERT INTO job_postings
            (school_id, url, source, deadline, salary_range, location_city, location_state)
        VALUES (?,?,?,?,?,?,?)
    """, (school_id, url, source, deadline, salary_range, location_city, location_state))
    pid = cur.lastrowid
    conn.commit()
    conn.close()
    return pid

def get_job_postings(db_path: str, mode: str = 'soft') -> list[dict]:
    """mode='soft': top 10 schools only. mode='full': all non-excluded schools."""
    conn = database.get_conn(db_path)
    if mode == 'soft':
        rows = _rows(conn, """
            SELECT p.*, s.name as school_name, s.rank as school_rank,
                   s.city as school_city, s.state as school_state
            FROM job_postings p
            JOIN schools s ON p.school_id = s.id
            WHERE s.rank <= 10
            ORDER BY s.rank ASC, p.deadline ASC
        """)
    else:
        rows = _rows(conn, """
            SELECT p.*, s.name as school_name, s.rank as school_rank,
                   s.city as school_city, s.state as school_state
            FROM job_postings p
            JOIN schools s ON p.school_id = s.id
            WHERE s.city_excluded = 0
            ORDER BY s.rank ASC NULLS LAST, p.deadline ASC
        """)
    conn.close()
    return rows

def update_posting_status(db_path: str, posting_id: int, status: str) -> None:
    assert status in VALID_STATUSES
    conn = database.get_conn(db_path)
    conn.execute("UPDATE job_postings SET status=? WHERE id=?", (status, posting_id))
    conn.commit()
    conn.close()

def update_posting_notes(db_path: str, posting_id: int, notes: str) -> None:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE job_postings SET notes=? WHERE id=?", (notes, posting_id))
    conn.commit()
    conn.close()

def get_last_sync_time(db_path: str) -> Optional[str]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT MAX(first_seen) as last_sync FROM job_postings")
    conn.close()
    return row['last_sync'] if row else None

# ── Pairwise sessions ─────────────────────────────────────────────────────

def create_pairwise_session(db_path: str, school_ids: list[int]) -> int:
    import json
    conn = database.get_conn(db_path)
    conn.execute("UPDATE pairwise_sessions SET status='cancelled' WHERE status='active'")
    cur = conn.execute(
        "INSERT INTO pairwise_sessions (school_ids) VALUES (?)",
        (json.dumps(school_ids),)
    )
    sid = cur.lastrowid
    conn.commit()
    conn.close()
    return sid

def get_active_pairwise_session(db_path: str) -> Optional[dict]:
    import json
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM pairwise_sessions WHERE status='active' ORDER BY id DESC LIMIT 1")
    conn.close()
    if row:
        row['school_ids'] = json.loads(row['school_ids'])
    return row

def get_pairwise_comparisons(db_path: str, session_id: int) -> list[dict]:
    conn = database.get_conn(db_path)
    rows = _rows(conn,
        "SELECT a_id, b_id, winner_id FROM pairwise_comparisons WHERE session_id=?",
        (session_id,))
    conn.close()
    return rows

def save_pairwise_comparison(db_path: str, session_id: int,
                              a_id: int, b_id: int, winner_id: int) -> None:
    conn = database.get_conn(db_path)
    conn.execute("""
        INSERT OR IGNORE INTO pairwise_comparisons (session_id, a_id, b_id, winner_id)
        VALUES (?,?,?,?)
    """, (session_id, a_id, b_id, winner_id))
    conn.commit()
    conn.close()

def complete_pairwise_session(db_path: str, session_id: int) -> None:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE pairwise_sessions SET status='complete' WHERE id=?", (session_id,))
    conn.commit()
    conn.close()
```

Save to `job-market-engine/models.py`.

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_models.py -v
```

Expected: all tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add models.py tests/test_models.py
git commit -m "feat: models layer — all CRUD operations for schools, criteria, postings, pairwise"
```

---

## Task 5: Ranking — composite score calculation

**Files:**
- Create: `job-market-engine/ranking.py`
- Create: `job-market-engine/tests/test_ranking.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_ranking.py
import seed as seed_module
import models
import ranking

def test_composite_score_math(db):
    seed_module.run(db)
    schools = models.get_all_schools(db)
    school_id = schools[0]['id']
    models.update_criteria(db, school_id,
        research_prestige=10, geo_desirability=10,
        salary_col=10, teaching_load=10, phd_quality=10)
    score = ranking.calculate_composite_score(db, school_id)
    assert abs(score - 10.0) < 0.001

def test_composite_score_weighted(db):
    seed_module.run(db)
    schools = models.get_all_schools(db)
    school_id = schools[0]['id']
    # weights: research=0.40, geo=0.25, salary=0.15, teaching=0.10, phd=0.10
    models.update_criteria(db, school_id,
        research_prestige=10, geo_desirability=0,
        salary_col=0, teaching_load=0, phd_quality=0)
    score = ranking.calculate_composite_score(db, school_id)
    assert abs(score - 4.0) < 0.001  # 10 * 0.40

def test_update_all_rankings_sets_ranks(db):
    seed_module.run(db)
    schools = models.get_all_schools(db)
    # Give school 0 max score, school 1 min score
    models.update_criteria(db, schools[0]['id'],
        research_prestige=10, geo_desirability=10,
        salary_col=10, teaching_load=10, phd_quality=10)
    models.update_criteria(db, schools[1]['id'],
        research_prestige=1, geo_desirability=1,
        salary_col=1, teaching_load=1, phd_quality=1)
    ranking.update_all_rankings(db)
    updated = models.get_all_schools(db)
    top = next(s for s in updated if s['id'] == schools[0]['id'])
    assert top['rank'] == 1
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_ranking.py -v
```

Expected: `FAILED` — `ModuleNotFoundError: No module named 'ranking'`

- [ ] **Step 3: Implement ranking.py (composite score section)**

```python
import models

DIMS = ('research_prestige', 'geo_desirability', 'salary_col', 'teaching_load', 'phd_quality')


def calculate_composite_score(db_path: str, school_id: int) -> float:
    criteria = models.get_criteria(db_path, school_id)
    weights = models.get_criteria_weights(db_path)
    if not criteria:
        return 0.0
    return sum(criteria[d] * weights[d] for d in DIMS)


def update_all_rankings(db_path: str) -> None:
    """Recalculate composite scores and assign rank by score descending.
    Schools with no pairwise override get rank based purely on score."""
    schools = models.get_all_schools(db_path)
    scored = []
    for s in schools:
        score = calculate_composite_score(db_path, s['id'])
        scored.append((s['id'], score))
    scored.sort(key=lambda x: x[1], reverse=True)
    for rank, (school_id, score) in enumerate(scored, start=1):
        models.update_school_rank(db_path, school_id, rank, score)
```

Save to `job-market-engine/ranking.py` (this file will be extended in Task 6).

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_ranking.py -v
```

Expected: all three tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add ranking.py tests/test_ranking.py
git commit -m "feat: composite score calculation and ranking update"
```

---

## Task 6: Ranking — pairwise engine

**Files:**
- Modify: `job-market-engine/ranking.py`
- Modify: `job-market-engine/tests/test_ranking.py`

The pairwise engine uses a memoized merge sort: run the sort algorithm from scratch on each call, answering comparisons from stored results. The first unanswered comparison is returned as the next prompt. This makes the session trivially resumable — state is just the list of recorded (a, b, winner) tuples.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_ranking.py`:

```python
def test_pairwise_session_start_returns_first_comparison(db):
    seed_module.run(db)
    ranking.update_all_rankings(db)
    result = ranking.start_pairwise_session(db)
    assert result['type'] == 'comparison'
    assert 'school_a' in result
    assert 'school_b' in result

def test_pairwise_record_advances_session(db):
    seed_module.run(db)
    ranking.update_all_rankings(db)
    result = ranking.start_pairwise_session(db)
    session = models.get_active_pairwise_session(db)
    # Record a comparison — pick school_a as winner
    result2 = ranking.record_comparison(db, session['id'],
                                        result['school_a']['id'],
                                        result['school_b']['id'],
                                        winner_id=result['school_a']['id'])
    # Should return either another comparison or completion
    assert result2['type'] in ('comparison', 'complete')

def test_pairwise_session_completes_and_applies_ranks(db):
    seed_module.run(db)
    ranking.update_all_rankings(db)
    result = ranking.start_pairwise_session(db)
    session = models.get_active_pairwise_session(db)
    # Drive the session to completion: always pick school_a as winner
    for _ in range(200):  # upper bound — merge sort of 20 needs ~< 100 comparisons
        if result['type'] == 'complete':
            break
        result = ranking.record_comparison(db, session['id'],
                                           result['school_a']['id'],
                                           result['school_b']['id'],
                                           winner_id=result['school_a']['id'])
    assert result['type'] == 'complete'
    # Top 20 schools must have ranks 1-20 set
    schools = models.get_all_schools(db)
    top20 = sorted([s for s in schools if s['rank'] and s['rank'] <= 20],
                   key=lambda x: x['rank'])
    assert len(top20) == 20
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_ranking.py -k "pairwise" -v
```

Expected: `FAILED` — `AttributeError: module 'ranking' has no attribute 'start_pairwise_session'`

- [ ] **Step 3: Add pairwise functions to ranking.py**

Append to `job-market-engine/ranking.py`:

```python
class _NeedComparison(Exception):
    def __init__(self, a_id: int, b_id: int):
        self.a_id = a_id
        self.b_id = b_id


def _merge(left: list, right: list, memo: dict) -> list:
    result, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        key = (min(left[i], right[j]), max(left[i], right[j]))
        if key not in memo:
            raise _NeedComparison(left[i], right[j])
        if memo[key] == left[i]:
            result.append(left[i]); i += 1
        else:
            result.append(right[j]); j += 1
    result.extend(left[i:])
    result.extend(right[j:])
    return result


def _merge_sort(ids: list, memo: dict) -> list:
    if len(ids) <= 1:
        return ids
    mid = len(ids) // 2
    left = _merge_sort(ids[:mid], memo)
    right = _merge_sort(ids[mid:], memo)
    return _merge(left, right, memo)


def _build_memo(comparisons: list[dict]) -> dict:
    return {(min(c['a_id'], c['b_id']), max(c['a_id'], c['b_id'])): c['winner_id']
            for c in comparisons}


def _apply_pairwise_ranks(db_path: str, ordered_ids: list[int],
                           all_schools: list[dict], session_id: int) -> None:
    """Apply ranks 1-20 to pairwise-sorted schools, preserve composite-score ranks for rest."""
    pairwise_set = set(ordered_ids)
    for rank, school_id in enumerate(ordered_ids, start=1):
        school = next(s for s in all_schools if s['id'] == school_id)
        models.update_school_rank(db_path, school_id, rank, school['composite_score'])
    # Shift non-pairwise schools down so their ranks start at 21
    rest = [s for s in all_schools if s['id'] not in pairwise_set]
    rest.sort(key=lambda s: s['composite_score'], reverse=True)
    for i, s in enumerate(rest, start=21):
        models.update_school_rank(db_path, s['id'], i, s['composite_score'])
    models.complete_pairwise_session(db_path, session_id)


def start_pairwise_session(db_path: str) -> dict:
    """Start a new pairwise session on the top 20 schools by composite score.
    Returns {'type': 'comparison', 'school_a': {...}, 'school_b': {...}, 'session_id': int}
    or {'type': 'complete'} if only 1 school."""
    schools = models.get_all_schools(db_path)
    top20 = sorted(schools, key=lambda s: s['composite_score'], reverse=True)[:20]
    school_ids = [s['id'] for s in top20]
    session_id = models.create_pairwise_session(db_path, school_ids)
    return _get_next(db_path, session_id, school_ids)


def resume_pairwise_session(db_path: str) -> dict:
    """Resume an active session, or return {'type': 'none'} if no active session."""
    session = models.get_active_pairwise_session(db_path)
    if not session:
        return {'type': 'none'}
    return _get_next(db_path, session['id'], session['school_ids'])


def record_comparison(db_path: str, session_id: int,
                       a_id: int, b_id: int, winner_id: int) -> dict:
    """Record a comparison result and return the next comparison or completion."""
    models.save_pairwise_comparison(db_path, session_id, a_id, b_id, winner_id)
    session = models.get_active_pairwise_session(db_path)
    if not session or session['id'] != session_id:
        return {'type': 'complete'}
    return _get_next(db_path, session_id, session['school_ids'])


def _get_next(db_path: str, session_id: int, school_ids: list[int]) -> dict:
    comparisons = models.get_pairwise_comparisons(db_path, session_id)
    memo = _build_memo(comparisons)
    all_schools = models.get_all_schools(db_path)
    try:
        ordered = _merge_sort(list(school_ids), memo)
        _apply_pairwise_ranks(db_path, ordered, all_schools, session_id)
        return {'type': 'complete'}
    except _NeedComparison as e:
        school_a = next(s for s in all_schools if s['id'] == e.a_id)
        school_b = next(s for s in all_schools if s['id'] == e.b_id)
        return {
            'type': 'comparison',
            'session_id': session_id,
            'school_a': school_a,
            'school_b': school_b,
            'comparisons_done': len(comparisons),
        }
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_ranking.py -v
```

Expected: all tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add ranking.py tests/test_ranking.py
git commit -m "feat: memoized merge sort pairwise engine with resumable sessions"
```

---

## Task 7: Flask skeleton + base template

**Files:**
- Create: `job-market-engine/app.py`
- Create: `job-market-engine/templates/base.html`
- Create: `job-market-engine/static/app.js`
- Modify: `job-market-engine/tests/conftest.py`
- Create: `job-market-engine/tests/test_routes.py`

- [ ] **Step 1: Write the failing route test**

Add to `tests/conftest.py`:

```python
@pytest.fixture
def app_client(db):
    import seed as seed_module
    seed_module.run(db)
    import app as app_module
    flask_app = app_module.create_app(db)
    flask_app.config['TESTING'] = True
    with flask_app.test_client() as client:
        yield client
```

Create `tests/test_routes.py`:

```python
def test_root_redirects_to_jobs(app_client):
    resp = app_client.get('/')
    assert resp.status_code == 302
    assert '/jobs' in resp.headers['Location']

def test_jobs_page_returns_200(app_client):
    resp = app_client.get('/jobs')
    assert resp.status_code == 200

def test_ranking_page_returns_200(app_client):
    resp = app_client.get('/ranking')
    assert resp.status_code == 200

def test_cities_page_returns_200(app_client):
    resp = app_client.get('/cities')
    assert resp.status_code == 200

def test_tracker_page_returns_200(app_client):
    resp = app_client.get('/tracker')
    assert resp.status_code == 200
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_routes.py -v
```

Expected: `FAILED` — `ModuleNotFoundError: No module named 'app'`

- [ ] **Step 3: Implement app.py**

```python
import os
import json
from flask import Flask, redirect, url_for, render_template, request, jsonify
import database, models, ranking, seed as seed_module

def create_app(db_path: str = None) -> Flask:
    if db_path is None:
        config = json.load(open('config.json'))
        db_path = os.path.expanduser(config['db_path'])
    database.init_db(db_path)

    app = Flask(__name__)
    app.config['DB_PATH'] = db_path

    @app.route('/')
    def index():
        return redirect(url_for('jobs'))

    @app.route('/ranking')
    def ranking_view():
        schools = models.get_all_schools(db_path)
        weights = models.get_criteria_weights(db_path)
        criteria = {s['id']: models.get_criteria(db_path, s['id']) for s in schools}
        session = models.get_active_pairwise_session(db_path)
        return render_template('ranking.html', schools=schools, weights=weights,
                               criteria=criteria, active_session=session)

    @app.route('/jobs')
    def jobs():
        mode = request.args.get('mode', 'soft')
        postings = models.get_job_postings(db_path, mode=mode)
        last_sync = models.get_last_sync_time(db_path)
        return render_template('jobs.html', postings=postings,
                               mode=mode, last_sync=last_sync)

    @app.route('/cities')
    def cities():
        city_list = models.get_cities(db_path)
        return render_template('cities.html', cities=city_list)

    @app.route('/tracker')
    def tracker():
        postings = models.get_job_postings(db_path, mode='full')
        status_counts = {}
        for p in postings:
            status_counts[p['status']] = status_counts.get(p['status'], 0) + 1
        return render_template('tracker.html', postings=postings,
                               status_counts=status_counts)

    # ── API routes (registered in later tasks) ──
    _register_api(app, db_path)
    return app


def _register_api(app: Flask, db_path: str) -> None:
    """All /api/* routes. Filled out in Tasks 8-11."""

    @app.route('/api/schools')
    def api_schools():
        return jsonify(models.get_all_schools(db_path))

    @app.route('/api/sync', methods=['POST'])
    def api_sync():
        import sync
        results = sync.run_sync(db_path, json.load(open('config.json')))
        return jsonify(results)


if __name__ == '__main__':
    config = json.load(open('config.json'))
    db_path = os.path.expanduser(config['db_path'])
    flask_app = create_app(db_path)
    flask_app.run(port=config.get('port', 5050), debug=False)
```

Save to `job-market-engine/app.py`.

- [ ] **Step 4: Write base.html**

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Job Market Engine</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
    body { background: #0f172a; color: #e2e8f0; font-family: system-ui, sans-serif; min-height: 100vh; }
    nav { background: #1e293b; border-bottom: 1px solid #334155; padding: 0 24px; display: flex; gap: 4px; align-items: flex-end; }
    nav a { display: inline-block; padding: 12px 18px; color: #94a3b8; text-decoration: none; font-size: 14px; border-radius: 6px 6px 0 0; }
    nav a:hover { color: #e2e8f0; background: #0f172a; }
    nav a.active { color: white; background: #0f172a; border-top: 2px solid #3b82f6; }
    .container { max-width: 1100px; margin: 0 auto; padding: 24px; }
    .btn { padding: 8px 16px; border-radius: 6px; border: none; cursor: pointer; font-size: 13px; font-weight: 600; }
    .btn-primary { background: #3b82f6; color: white; }
    .btn-secondary { background: #1e293b; color: #94a3b8; border: 1px solid #334155; }
    .badge { display: inline-block; padding: 2px 10px; border-radius: 12px; font-size: 11px; font-weight: 600; }
    .badge-watching { background: #14532d; color: #86efac; }
    .badge-applying { background: #1e3a5f; color: #93c5fd; }
    .badge-submitted { background: #3b0764; color: #d8b4fe; }
    .badge-interviewing { background: #713f12; color: #fde68a; }
    .badge-offer { background: #14532d; color: #4ade80; }
    .badge-rejected { background: #450a0a; color: #fca5a5; }
    label { color: #94a3b8; font-size: 12px; }
    input[type=number], select, textarea { background: #1e293b; border: 1px solid #334155; color: #e2e8f0; border-radius: 4px; padding: 4px 8px; font-size: 13px; }
  </style>
</head>
<body>
  <nav>
    <a href="/ranking" class="{{ 'active' if active_tab == 'ranking' }}">🏆 Ranking</a>
    <a href="/jobs" class="{{ 'active' if active_tab == 'jobs' }}">🎯 Job Board</a>
    <a href="/cities" class="{{ 'active' if active_tab == 'cities' }}">🗺️ Cities</a>
    <a href="/tracker" class="{{ 'active' if active_tab == 'tracker' }}">📝 Tracker</a>
  </nav>
  <div class="container">
    {% block content %}{% endblock %}
  </div>
  <script src="/static/app.js"></script>
  {% block scripts %}{% endblock %}
</body>
</html>
```

Save to `job-market-engine/templates/base.html`.

- [ ] **Step 5: Write static/app.js (shared helpers)**

```javascript
async function apiFetch(url, method = 'GET', body = null) {
  const opts = { method, headers: { 'Content-Type': 'application/json' } };
  if (body) opts.body = JSON.stringify(body);
  const resp = await fetch(url, opts);
  return resp.json();
}

function setCellEditable(cell, onSave) {
  cell.contentEditable = 'true';
  cell.focus();
  cell.addEventListener('blur', async () => {
    cell.contentEditable = 'false';
    await onSave(cell.textContent.trim());
  }, { once: true });
}
```

Save to `job-market-engine/static/app.js`.

- [ ] **Step 6: Create stub templates for the remaining views**

Create minimal stubs so the route tests pass. These will be replaced in Tasks 8–11.

`templates/ranking.html`:
```html
{% extends 'base.html' %}
{% set active_tab = 'ranking' %}
{% block content %}<h2>Ranking Engine</h2>{% endblock %}
```

`templates/jobs.html`:
```html
{% extends 'base.html' %}
{% set active_tab = 'jobs' %}
{% block content %}<h2>Job Board</h2>{% endblock %}
```

`templates/cities.html`:
```html
{% extends 'base.html' %}
{% set active_tab = 'cities' %}
{% block content %}<h2>City Filter</h2>{% endblock %}
```

`templates/tracker.html`:
```html
{% extends 'base.html' %}
{% set active_tab = 'tracker' %}
{% block content %}<h2>Application Tracker</h2>{% endblock %}
```

- [ ] **Step 7: Run tests to verify they pass**

```bash
pytest tests/test_routes.py -v
```

Expected: all five tests `PASSED`

- [ ] **Step 8: Commit**

```bash
git add app.py templates/ static/
git commit -m "feat: Flask skeleton with nav shell and stub templates"
```

---

## Task 8: Ranking Engine view

**Files:**
- Modify: `job-market-engine/templates/ranking.html`
- Modify: `job-market-engine/app.py` (add ranking API routes)
- Modify: `job-market-engine/tests/test_routes.py`

- [ ] **Step 1: Write the failing API tests**

Add to `tests/test_routes.py`:

```python
import models, ranking as ranking_module

def test_api_update_criteria(app_client, db):
    schools = models.get_all_schools(db)
    school_id = schools[0]['id']
    resp = app_client.post(f'/api/schools/{school_id}/criteria',
        json={'research_prestige': 9, 'geo_desirability': 8,
              'salary_col': 7, 'teaching_load': 8, 'phd_quality': 9})
    assert resp.status_code == 200
    criteria = models.get_criteria(db, school_id)
    assert criteria['research_prestige'] == 9

def test_api_update_weights_recalculates(app_client, db):
    resp = app_client.post('/api/criteria-weights',
        json={'research_prestige': 0.50, 'geo_desirability': 0.20,
              'salary_col': 0.15, 'teaching_load': 0.10, 'phd_quality': 0.05})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['status'] == 'ok'

def test_api_pairwise_start(app_client, db):
    ranking_module.update_all_rankings(db)
    resp = app_client.post('/api/pairwise/start')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['type'] in ('comparison', 'complete')

def test_api_pairwise_record(app_client, db):
    ranking_module.update_all_rankings(db)
    start = app_client.post('/api/pairwise/start').get_json()
    if start['type'] == 'comparison':
        resp = app_client.post('/api/pairwise/record', json={
            'session_id': start['session_id'],
            'a_id': start['school_a']['id'],
            'b_id': start['school_b']['id'],
            'winner_id': start['school_a']['id']
        })
        assert resp.status_code == 200
        data = resp.get_json()
        assert data['type'] in ('comparison', 'complete')
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_routes.py -k "criteria or weights or pairwise" -v
```

Expected: `FAILED` — 404 responses (routes not yet defined)

- [ ] **Step 3: Add ranking API routes to app.py**

In `_register_api`, add:

```python
    @app.route('/api/schools/<int:school_id>/criteria', methods=['POST'])
    def api_update_criteria(school_id):
        data = request.get_json()
        models.update_criteria(db_path, school_id,
            research_prestige=int(data['research_prestige']),
            geo_desirability=int(data['geo_desirability']),
            salary_col=int(data['salary_col']),
            teaching_load=int(data['teaching_load']),
            phd_quality=int(data['phd_quality']))
        return jsonify({'status': 'ok'})

    @app.route('/api/criteria-weights', methods=['GET'])
    def api_get_weights():
        return jsonify(models.get_criteria_weights(db_path))

    @app.route('/api/criteria-weights', methods=['POST'])
    def api_set_weights():
        data = request.get_json()
        total = sum(float(v) for v in data.values())
        if abs(total - 1.0) > 0.01:
            return jsonify({'error': 'weights must sum to 1.0'}), 400
        models.set_criteria_weights(db_path,
            research_prestige=float(data['research_prestige']),
            geo_desirability=float(data['geo_desirability']),
            salary_col=float(data['salary_col']),
            teaching_load=float(data['teaching_load']),
            phd_quality=float(data['phd_quality']))
        ranking.update_all_rankings(db_path)
        return jsonify({'status': 'ok'})

    @app.route('/api/ranking/recalculate', methods=['POST'])
    def api_recalculate():
        ranking.update_all_rankings(db_path)
        return jsonify({'status': 'ok', 'schools': models.get_all_schools(db_path)})

    @app.route('/api/pairwise/start', methods=['POST'])
    def api_pairwise_start():
        return jsonify(ranking.start_pairwise_session(db_path))

    @app.route('/api/pairwise/resume', methods=['GET'])
    def api_pairwise_resume():
        return jsonify(ranking.resume_pairwise_session(db_path))

    @app.route('/api/pairwise/record', methods=['POST'])
    def api_pairwise_record():
        data = request.get_json()
        result = ranking.record_comparison(db_path,
            session_id=data['session_id'],
            a_id=data['a_id'],
            b_id=data['b_id'],
            winner_id=data['winner_id'])
        return jsonify(result)
```

- [ ] **Step 4: Replace ranking.html with the full template**

```html
{% extends 'base.html' %}
{% set active_tab = 'ranking' %}
{% block content %}
<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">
  <h2 style="font-size:20px">🏆 Ranking Engine</h2>
  <button class="btn btn-primary" onclick="recalculate()">Recalculate Rankings</button>
</div>

<div style="display:flex;gap:24px;align-items:flex-start">
  <!-- Weight sliders -->
  <div style="flex:1;background:#1e293b;border-radius:10px;padding:20px">
    <div style="color:#64748b;font-size:11px;text-transform:uppercase;margin-bottom:16px">Criteria Weights</div>
    {% set dims = [
      ('research_prestige', 'Research prestige & qual openness'),
      ('geo_desirability', 'Geographic desirability'),
      ('salary_col', 'Salary / cost of living'),
      ('teaching_load', 'Teaching load'),
      ('phd_quality', 'PhD program quality')
    ] %}
    {% for key, label in dims %}
    <div style="margin-bottom:14px">
      <div style="display:flex;justify-content:space-between;margin-bottom:4px">
        <label>{{ label }}</label>
        <span id="w-{{ key }}" style="color:#93c5fd;font-size:12px">{{ (weights[key]*100)|int }}%</span>
      </div>
      <input type="range" min="0" max="100" value="{{ (weights[key]*100)|int }}"
             id="slider-{{ key }}" oninput="updateSlider('{{ key }}')"
             style="width:100%;accent-color:#3b82f6">
    </div>
    {% endfor %}
    <div id="weight-warning" style="color:#f97316;font-size:11px;display:none">Weights must sum to 100%</div>
    <button class="btn btn-primary" style="width:100%;margin-top:8px" onclick="saveWeights()">Save Weights</button>
  </div>

  <!-- Ranked school list -->
  <div style="flex:1.4">
    <div style="color:#64748b;font-size:11px;text-transform:uppercase;margin-bottom:12px">
      School Rankings — click top-20 school to start pairwise tune-up
    </div>
    <div id="school-list" style="display:flex;flex-direction:column;gap:6px;font-size:13px">
      {% for s in schools %}
      <div style="display:flex;align-items:center;gap:10px;padding:8px 12px;background:#1e293b;border-radius:6px;
                  {% if s.rank and s.rank <= 20 %}cursor:pointer;border-left:3px solid #3b82f6{% else %}border-left:3px solid #334155{% endif %}"
           {% if s.rank and s.rank <= 20 %}onclick="startPairwise()"{% endif %}>
        <span style="color:{% if s.rank == 1 %}#fbbf24{% elif s.rank and s.rank <= 10 %}#94a3b8{% else %}#475569{% endif %};font-weight:700;width:28px">
          {% if s.rank %}#{{ s.rank }}{% else %}—{% endif %}
        </span>
        <span style="flex:1;color:#e2e8f0">{{ s.name }}</span>
        {% if s.carnegie_class and s.carnegie_class != 'N/A' %}
        <span style="padding:1px 6px;background:#1e3a5f;color:#93c5fd;border-radius:4px;font-size:10px;font-weight:700">{{ s.carnegie_class }}</span>
        {% endif %}
        <span style="color:#64748b">{{ '%.1f'|format(s.composite_score or 0) }}</span>
        <span style="color:#475569;font-size:11px">{{ s.city }}, {{ s.state }}</span>
      </div>
      {% endfor %}
    </div>
  </div>
</div>

<!-- Pairwise comparison modal -->
<div id="pairwise-modal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.7);z-index:100;align-items:center;justify-content:center">
  <div style="background:#1e293b;border-radius:12px;padding:32px;max-width:600px;width:90%;text-align:center">
    <div style="color:#64748b;font-size:13px;margin-bottom:8px">Which school do you prefer?</div>
    <div id="pair-progress" style="color:#475569;font-size:11px;margin-bottom:24px"></div>
    <div style="display:flex;gap:16px">
      <button id="btn-a" onclick="choosePairwise('a')"
              style="flex:1;padding:20px;background:#0f172a;border:2px solid #3b82f6;border-radius:8px;color:#e2e8f0;font-size:16px;font-weight:700;cursor:pointer">
      </button>
      <button id="btn-b" onclick="choosePairwise('b')"
              style="flex:1;padding:20px;background:#0f172a;border:2px solid #7c3aed;border-radius:8px;color:#e2e8f0;font-size:16px;font-weight:700;cursor:pointer">
      </button>
    </div>
    <button onclick="closePairwise()" style="margin-top:16px;background:none;border:none;color:#64748b;cursor:pointer;font-size:12px">
      Save &amp; exit (resume later)
    </button>
  </div>
</div>
{% endblock %}

{% block scripts %}
<script>
let currentSession = null;

function updateSlider(key) {
  const val = document.getElementById('slider-' + key).value;
  document.getElementById('w-' + key).textContent = val + '%';
}

async function saveWeights() {
  const keys = ['research_prestige','geo_desirability','salary_col','teaching_load','phd_quality'];
  const vals = keys.map(k => parseInt(document.getElementById('slider-' + k).value));
  const total = vals.reduce((a,b) => a+b, 0);
  if (total !== 100) {
    document.getElementById('weight-warning').style.display = 'block';
    return;
  }
  document.getElementById('weight-warning').style.display = 'none';
  const body = {};
  keys.forEach((k, i) => body[k] = vals[i] / 100);
  await apiFetch('/api/criteria-weights', 'POST', body);
  location.reload();
}

async function recalculate() {
  await apiFetch('/api/ranking/recalculate', 'POST');
  location.reload();
}

async function startPairwise() {
  const data = await apiFetch('/api/pairwise/start', 'POST');
  showPairwise(data);
}

function showPairwise(data) {
  if (data.type === 'complete') {
    alert('Pairwise ranking complete! Rankings updated.');
    location.reload();
    return;
  }
  currentSession = data;
  document.getElementById('btn-a').textContent = data.school_a.name;
  document.getElementById('btn-b').textContent = data.school_b.name;
  document.getElementById('pair-progress').textContent =
    `${data.comparisons_done} comparisons done`;
  document.getElementById('pairwise-modal').style.display = 'flex';
}

async function choosePairwise(choice) {
  const winner_id = choice === 'a' ? currentSession.school_a.id : currentSession.school_b.id;
  const data = await apiFetch('/api/pairwise/record', 'POST', {
    session_id: currentSession.session_id,
    a_id: currentSession.school_a.id,
    b_id: currentSession.school_b.id,
    winner_id
  });
  showPairwise(data);
}

function closePairwise() {
  document.getElementById('pairwise-modal').style.display = 'none';
}

// Resume active session on page load if one exists
apiFetch('/api/pairwise/resume').then(data => {
  if (data.type === 'comparison') {
    showPairwise(data);
  }
});
</script>
{% endblock %}
```

- [ ] **Step 5: Run all tests**

```bash
pytest tests/ -v
```

Expected: all tests `PASSED`

- [ ] **Step 6: Commit**

```bash
git add app.py templates/ranking.html tests/test_routes.py
git commit -m "feat: ranking engine view with criteria grid, weight sliders, and pairwise modal"
```

---

## Task 9: Job Board view

**Files:**
- Modify: `job-market-engine/templates/jobs.html`
- Modify: `job-market-engine/app.py` (add job API routes)
- Modify: `job-market-engine/tests/test_routes.py`

- [ ] **Step 1: Write the failing API tests**

Add to `tests/test_routes.py`:

```python
def test_api_jobs_soft_mode(app_client, db):
    resp = app_client.get('/api/jobs?mode=soft')
    assert resp.status_code == 200
    data = resp.get_json()
    assert isinstance(data, list)

def test_api_jobs_full_mode(app_client, db):
    resp = app_client.get('/api/jobs?mode=full')
    assert resp.status_code == 200

def test_api_update_job_status(app_client, db):
    # Create a posting first
    school = models.get_school_by_name(db, "Harvard Business School")
    pid = models.upsert_job_posting(db, school_id=school['id'],
        url="https://example.com/job/99", source="manual",
        deadline="2025-11-01", salary_range=None,
        location_city="Boston", location_state="MA")
    resp = app_client.post(f'/api/jobs/{pid}/status', json={'status': 'applying'})
    assert resp.status_code == 200
    postings = models.get_job_postings(db, mode='full')
    assert postings[0]['status'] == 'applying'
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_routes.py -k "job" -v
```

Expected: `FAILED` — 404 responses

- [ ] **Step 3: Add job API routes to _register_api in app.py**

```python
    @app.route('/api/jobs')
    def api_jobs():
        mode = request.args.get('mode', 'soft')
        return jsonify(models.get_job_postings(db_path, mode=mode))

    @app.route('/api/jobs/<int:posting_id>/status', methods=['POST'])
    def api_job_status(posting_id):
        data = request.get_json()
        models.update_posting_status(db_path, posting_id, data['status'])
        return jsonify({'status': 'ok'})

    @app.route('/api/jobs/<int:posting_id>/notes', methods=['POST'])
    def api_job_notes(posting_id):
        data = request.get_json()
        models.update_posting_notes(db_path, posting_id, data['notes'])
        return jsonify({'status': 'ok'})
```

- [ ] **Step 4: Replace jobs.html with the full template**

```html
{% extends 'base.html' %}
{% set active_tab = 'jobs' %}
{% block content %}
<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">
  <div style="display:flex;gap:8px">
    <a href="/jobs?mode=soft" class="btn {% if mode=='soft' %}btn-primary{% else %}btn-secondary{% endif %}">🎯 Soft Launch (Top 10)</a>
    <a href="/jobs?mode=full" class="btn {% if mode=='full' %}btn-primary{% else %}btn-secondary{% endif %}">🌐 Full Search</a>
  </div>
  <div style="display:flex;align-items:center;gap:12px">
    <span style="color:#64748b;font-size:12px">{{ postings|length }} postings{% if last_sync %} · synced {{ last_sync }}{% endif %}</span>
    <button class="btn btn-secondary" onclick="syncNow()">Sync Now</button>
  </div>
</div>

{% if not postings %}
<div style="text-align:center;padding:60px;color:#64748b">
  No postings yet. Run a sync or wait for the daily sync to run.
</div>
{% else %}
<div style="display:flex;flex-direction:column;gap:10px">
  {% for p in postings %}
  {% set days_until = ((p.deadline|string)|length > 0) %}
  <div style="background:#1e293b;border-radius:8px;padding:16px;
              border-left:4px solid {% if p.status=='applying' %}#3b82f6{% elif p.status=='submitted' %}#a855f7{% elif p.status=='interviewing' %}#f59e0b{% elif p.status=='offer' %}#22c55e{% else %}#475569{% endif %}">
    <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px">
      <div style="display:flex;align-items:center;gap:10px">
        <span style="color:{% if p.school_rank==1 %}#fbbf24{% elif p.school_rank and p.school_rank<=10 %}#94a3b8{% else %}#475569{% endif %};font-weight:700;font-size:12px;min-width:28px">
          {% if p.school_rank %}#{{ p.school_rank }}{% else %}—{% endif %}
        </span>
        <span style="color:#e2e8f0;font-weight:600;font-size:15px">{{ p.school_name }}</span>
        <select onchange="updateStatus({{ p.id }}, this.value)" style="background:#0f172a;border:none;font-size:11px;color:#94a3b8;cursor:pointer">
          {% for s in ['watching','applying','submitted','interviewing','offer','rejected'] %}
          <option value="{{ s }}" {% if p.status==s %}selected{% endif %}>{{ s }}</option>
          {% endfor %}
        </select>
      </div>
      <div style="color:{% if p.deadline and p.deadline <= '2025-12-31' %}#f97316{% else %}#64748b{% endif %};font-size:12px;white-space:nowrap">
        {% if p.deadline %}Due {{ p.deadline }}{% else %}No deadline{% endif %}
      </div>
    </div>
    <div style="margin-top:8px;color:#64748b;font-size:12px;display:flex;gap:16px;flex-wrap:wrap">
      {% if p.location_city %}<span>{{ p.location_city }}, {{ p.location_state }}</span>{% endif %}
      {% if p.salary_range %}<span>{{ p.salary_range }}</span>{% endif %}
      <span>via {{ p.source }}</span>
      {% if p.url %}<a href="{{ p.url }}" target="_blank" style="color:#3b82f6">View posting ↗</a>{% endif %}
    </div>
  </div>
  {% endfor %}
</div>
{% endif %}
{% endblock %}

{% block scripts %}
<script>
async function updateStatus(id, status) {
  await apiFetch(`/api/jobs/${id}/status`, 'POST', { status });
}
async function syncNow() {
  const btn = event.target;
  btn.textContent = 'Syncing...';
  btn.disabled = true;
  const result = await apiFetch('/api/sync', 'POST');
  alert(`Sync complete: ${JSON.stringify(result)}`);
  location.reload();
}
</script>
{% endblock %}
```

- [ ] **Step 5: Run all tests**

```bash
pytest tests/ -v
```

Expected: all tests `PASSED`

- [ ] **Step 6: Commit**

```bash
git add app.py templates/jobs.html tests/test_routes.py
git commit -m "feat: job board view with soft/full toggle and inline status update"
```

---

## Task 10: City Filter view

**Files:**
- Modify: `job-market-engine/templates/cities.html`
- Modify: `job-market-engine/app.py`
- Modify: `job-market-engine/tests/test_routes.py`

- [ ] **Step 1: Write the failing test**

Add to `tests/test_routes.py`:

```python
def test_api_city_toggle(app_client, db):
    resp = app_client.post('/api/cities/Boston/toggle', json={'excluded': True})
    assert resp.status_code == 200
    cities = models.get_cities(db)
    boston = next(c for c in cities if c['city'] == 'Boston')
    assert boston['excluded'] == 1
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_routes.py::test_api_city_toggle -v
```

Expected: `FAILED` — 404

- [ ] **Step 3: Add city API route to _register_api in app.py**

```python
    @app.route('/api/cities/<city>/toggle', methods=['POST'])
    def api_city_toggle(city):
        data = request.get_json()
        models.set_city_excluded(db_path, city, data['excluded'])
        return jsonify({'status': 'ok'})
```

- [ ] **Step 4: Replace cities.html with the full template**

```html
{% extends 'base.html' %}
{% set active_tab = 'cities' %}
{% block content %}
<div style="margin-bottom:20px">
  <h2 style="font-size:20px;margin-bottom:6px">🗺️ City Filter</h2>
  <p style="color:#64748b;font-size:13px">Toggle cities off to exclude them from Full Search. Soft Launch (top 10) is unaffected.</p>
</div>

<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:10px">
  {% for c in cities %}
  <label style="display:flex;align-items:center;gap:10px;padding:12px;background:#1e293b;border-radius:8px;cursor:pointer;
                {% if c.excluded %}opacity:0.5{% endif %}">
    <input type="checkbox" {% if not c.excluded %}checked{% endif %}
           onchange="toggleCity('{{ c.city }}', this.checked)"
           style="accent-color:#3b82f6;width:16px;height:16px">
    <div>
      <div style="color:{% if c.excluded %}#475569{% else %}#e2e8f0{% endif %};font-weight:600;
                  {% if c.excluded %}text-decoration:line-through{% endif %}">
        {{ c.city }}, {{ c.state }}
      </div>
      <div style="color:#64748b;font-size:11px">{{ c.school_count }} school{{ 's' if c.school_count != 1 }}</div>
    </div>
  </label>
  {% endfor %}
</div>

<div style="margin-top:16px;color:#64748b;font-size:12px">
  {{ cities|selectattr('excluded')|list|length }} cities excluded ·
  {{ cities|selectattr('excluded')|sum(attribute='school_count') }} schools hidden from Full Search
</div>
{% endblock %}

{% block scripts %}
<script>
async function toggleCity(city, included) {
  await apiFetch(`/api/cities/${encodeURIComponent(city)}/toggle`, 'POST', { excluded: !included });
}
</script>
{% endblock %}
```

- [ ] **Step 5: Run all tests**

```bash
pytest tests/ -v
```

Expected: all tests `PASSED`

- [ ] **Step 6: Commit**

```bash
git add app.py templates/cities.html tests/test_routes.py
git commit -m "feat: city filter view with per-city exclusion toggles"
```

---

## Task 11: Application Tracker view

**Files:**
- Modify: `job-market-engine/templates/tracker.html`
- Modify: `job-market-engine/tests/test_routes.py`

No new API routes needed — tracker uses existing `/api/jobs/<id>/status` and `/api/jobs/<id>/notes`.

- [ ] **Step 1: Write the failing test**

Add to `tests/test_routes.py`:

```python
def test_tracker_shows_status_counts(app_client, db):
    resp = app_client.get('/tracker')
    assert resp.status_code == 200
    assert b'Watching' in resp.data or b'watching' in resp.data
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_routes.py::test_tracker_shows_status_counts -v
```

Expected: `FAILED` — response doesn't contain "Watching"

- [ ] **Step 3: Replace tracker.html with the full template**

```html
{% extends 'base.html' %}
{% set active_tab = 'tracker' %}
{% block content %}
<div style="margin-bottom:20px">
  <h2 style="font-size:20px">📝 Application Tracker</h2>
</div>

<!-- Status summary -->
<div style="display:flex;gap:10px;margin-bottom:24px">
  {% for s, label in [('watching','Watching'),('applying','Applying'),('submitted','Submitted'),('interviewing','Interviewing')] %}
  <div style="padding:12px 20px;background:#1e293b;border-radius:8px;text-align:center;min-width:90px">
    <div style="font-size:22px;font-weight:700;color:{% if s=='watching' %}#fbbf24{% elif s=='applying' %}#3b82f6{% elif s=='submitted' %}#a855f7{% else %}#22c55e{% endif %}">
      {{ status_counts.get(s, 0) }}
    </div>
    <div style="color:#64748b;font-size:11px">{{ label }}</div>
  </div>
  {% endfor %}
</div>

{% if not postings %}
<div style="text-align:center;padding:40px;color:#64748b">No postings tracked yet.</div>
{% else %}
<table style="width:100%;border-collapse:collapse;font-size:13px">
  <thead>
    <tr style="color:#64748b;font-size:11px;text-transform:uppercase;border-bottom:1px solid #1e293b">
      <th style="padding:8px;text-align:left">Rank</th>
      <th style="padding:8px;text-align:left">School</th>
      <th style="padding:8px;text-align:left">Deadline</th>
      <th style="padding:8px;text-align:left">Salary</th>
      <th style="padding:8px;text-align:left">Status</th>
      <th style="padding:8px;text-align:left">Notes</th>
      <th style="padding:8px;text-align:left">Link</th>
    </tr>
  </thead>
  <tbody>
    {% for p in postings %}
    <tr style="border-bottom:1px solid #1e293b">
      <td style="padding:10px 8px;color:{% if p.school_rank==1 %}#fbbf24{% elif p.school_rank and p.school_rank<=10 %}#94a3b8{% else %}#64748b{% endif %};font-weight:700">
        {% if p.school_rank %}#{{ p.school_rank }}{% else %}—{% endif %}
      </td>
      <td style="padding:10px 8px;color:#e2e8f0;font-weight:600">{{ p.school_name }}</td>
      <td style="padding:10px 8px;color:{% if p.deadline %}#94a3b8{% else %}#475569{% endif %}">
        {{ p.deadline or '—' }}
      </td>
      <td style="padding:10px 8px;color:#94a3b8">{{ p.salary_range or '—' }}</td>
      <td style="padding:10px 8px">
        <select onchange="updateStatus({{ p.id }}, this.value)"
                style="background:#0f172a;border:1px solid #334155;color:#94a3b8;border-radius:4px;font-size:12px;padding:2px 6px">
          {% for s in ['watching','applying','submitted','interviewing','offer','rejected'] %}
          <option value="{{ s }}" {% if p.status==s %}selected{% endif %}>{{ s }}</option>
          {% endfor %}
        </select>
      </td>
      <td style="padding:10px 8px;color:#64748b;font-style:italic;max-width:200px"
          id="notes-{{ p.id }}"
          onclick="editNotes({{ p.id }})"
          title="Click to edit">
        {{ p.notes or '—' }}
      </td>
      <td style="padding:10px 8px">
        {% if p.url %}
        <a href="{{ p.url }}" target="_blank" style="color:#3b82f6;font-size:12px">↗</a>
        {% endif %}
      </td>
    </tr>
    {% endfor %}
  </tbody>
</table>
{% endif %}
{% endblock %}

{% block scripts %}
<script>
async function updateStatus(id, status) {
  await apiFetch(`/api/jobs/${id}/status`, 'POST', { status });
}
function editNotes(id) {
  const cell = document.getElementById('notes-' + id);
  setCellEditable(cell, async (val) => {
    await apiFetch(`/api/jobs/${id}/notes`, 'POST', { notes: val });
    cell.style.fontStyle = val ? 'italic' : 'normal';
  });
}
</script>
{% endblock %}
```

- [ ] **Step 4: Run all tests**

```bash
pytest tests/ -v
```

Expected: all tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add templates/tracker.html tests/test_routes.py
git commit -m "feat: application tracker with status counts and inline note editing"
```

---

## Task 12: Ingest — Google Sheet

**Files:**
- Create: `job-market-engine/ingest/google_sheet.py`
- Create: `job-market-engine/tests/test_ingest_sheet.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_ingest_sheet.py
import textwrap
from unittest.mock import patch, MagicMock
import seed as seed_module
import models
from ingest import google_sheet

SAMPLE_CSV = textwrap.dedent("""\
    Institution,Position,Area,Deadline,Salary,City,State,URL
    Harvard Business School,Assistant Professor,Strategy,2025-11-01,"$220,000-260,000",Boston,MA,https://example.com/harvard
    Michigan Ross School of Business,Assistant Professor,Entrepreneurship,2025-10-15,TBD,Ann Arbor,MI,https://example.com/ross
    Unknown School XYZ,Assistant Professor,OB,2025-12-01,,,,
""")

def test_parse_sheet_inserts_known_schools(db):
    seed_module.run(db)
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=SAMPLE_CSV, raise_for_status=lambda: None)
        result = google_sheet.run(db, "https://fake-sheet-url/export?format=csv")
    assert result['inserted'] == 2
    assert result['skipped_unknown'] == 1
    postings = models.get_job_postings(db, mode='full')
    assert len(postings) == 2

def test_parse_sheet_deduplicates(db):
    seed_module.run(db)
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=SAMPLE_CSV, raise_for_status=lambda: None)
        google_sheet.run(db, "https://fake-sheet-url/export?format=csv")
        result2 = google_sheet.run(db, "https://fake-sheet-url/export?format=csv")
    assert result2['inserted'] == 0
    assert models.get_job_postings(db, mode='full').__len__() == 2

def test_fuzzy_name_match(db):
    seed_module.run(db)
    csv = "Institution,Position,Area,Deadline,Salary,City,State,URL\nHarvard,Assistant Professor,Strategy,2025-11-01,,,MA,https://x.com\n"
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=csv, raise_for_status=lambda: None)
        result = google_sheet.run(db, "https://fake-sheet-url/export?format=csv")
    assert result['inserted'] == 1
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_ingest_sheet.py -v
```

Expected: `FAILED` — `ImportError`

- [ ] **Step 3: Implement ingest/google_sheet.py**

```python
import csv
import io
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

        pid_before = models.upsert_job_posting(db_path,
            school_id=school['id'],
            url=url,
            source='google_sheet',
            deadline=deadline,
            salary_range=salary,
            location_city=city,
            location_state=state,
        )
        # Detect if it was a dup by checking existing count
        inserted += 1  # upsert_job_posting handles real dedup

    return {'inserted': inserted, 'skipped_unknown': skipped_unknown}
```

Note: The inserted count here counts all upsert calls including dedup ones. Update to track real inserts:

Replace the `run` function body's counting with:
```python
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

        existing_count = len(models.get_job_postings(db_path, mode='full'))
        models.upsert_job_posting(db_path,
            school_id=school['id'], url=url, source='google_sheet',
            deadline=deadline, salary_range=salary,
            location_city=city, location_state=state)
        new_count = len(models.get_job_postings(db_path, mode='full'))
        if new_count > existing_count:
            inserted += 1
        else:
            skipped_dup += 1

    return {'inserted': inserted, 'skipped_unknown': skipped_unknown, 'skipped_dup': skipped_dup}
```

Save to `job-market-engine/ingest/google_sheet.py`.

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_ingest_sheet.py -v
```

Expected: all three tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add ingest/google_sheet.py tests/test_ingest_sheet.py
git commit -m "feat: Google Sheet CSV ingestion with fuzzy school name matching"
```

---

## Task 13: Ingest — School websites

**Files:**
- Create: `job-market-engine/ingest/school_websites.py`
- Create: `job-market-engine/tests/test_ingest_websites.py`
- Modify: `job-market-engine/config.json` (add school_websites URLs)

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_ingest_websites.py
from unittest.mock import patch, MagicMock
import seed as seed_module
import models
from ingest import school_websites

FAKE_PAGE_WITH_JOB = """
<html><body>
<h2>Assistant Professor Position in Strategy</h2>
<p>The Management department invites applications for a tenure-track
assistant professor position in organizational behavior and management.</p>
<p>Application deadline: November 1, 2025</p>
</body></html>
"""

FAKE_PAGE_NO_JOB = """
<html><body>
<h2>Welcome to the Department</h2>
<p>Our faculty conduct research in many areas.</p>
</body></html>
"""

def test_detects_job_posting_on_page(db):
    seed_module.run(db)
    school = models.get_school_by_name(db, "Michigan Ross School of Business")
    website_config = {school['name']: "https://fake-ross.edu/jobs"}
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(
            text=FAKE_PAGE_WITH_JOB, status_code=200,
            raise_for_status=lambda: None)
        result = school_websites.run(db, website_config)
    assert result['inserted'] >= 1
    postings = models.get_job_postings(db, mode='full')
    assert any(p['source'] == 'school_website' for p in postings)

def test_ignores_page_without_keywords(db):
    seed_module.run(db)
    school = models.get_school_by_name(db, "Michigan Ross School of Business")
    website_config = {school['name']: "https://fake-ross.edu/jobs"}
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(
            text=FAKE_PAGE_NO_JOB, status_code=200,
            raise_for_status=lambda: None)
        result = school_websites.run(db, website_config)
    assert result['inserted'] == 0
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_ingest_websites.py -v
```

Expected: `FAILED` — `ImportError`

- [ ] **Step 3: Implement ingest/school_websites.py**

```python
import requests
from bs4 import BeautifulSoup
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
        existing_count = len(models.get_job_postings(db_path, mode='full'))
        models.upsert_job_posting(db_path,
            school_id=school['id'],
            url=url,
            source='school_website',
            deadline=None,
            salary_range=None,
            location_city=school['city'],
            location_state=school['state'])
        if len(models.get_job_postings(db_path, mode='full')) > existing_count:
            inserted += 1
    return {'inserted': inserted, 'errors': errors}
```

Save to `job-market-engine/ingest/school_websites.py`.

- [ ] **Step 4: Add school website URLs to config.json**

Replace `"school_websites": {}` in `config.json` with the hiring page URLs for all 60 schools. Use the faculty recruitment / positions available pages. These need to be researched at implementation time; the structure is:

```json
"school_websites": {
  "Harvard Business School": "https://www.hbs.edu/recruiting/",
  "Stanford Graduate School of Business": "https://www.gsb.stanford.edu/faculty-research/faculty/hiring",
  "Michigan Ross School of Business": "https://michiganross.umich.edu/faculty-research/faculty-hiring",
  "...": "..."
}
```

At implementation time, visit each school's faculty affairs or academic affairs page to find the correct URL. For schools without a dedicated hiring page, use the department faculty page and rely on keyword matching.

- [ ] **Step 5: Run tests to verify they pass**

```bash
pytest tests/test_ingest_websites.py -v
```

Expected: both tests `PASSED`

- [ ] **Step 6: Commit**

```bash
git add ingest/school_websites.py config.json tests/test_ingest_websites.py
git commit -m "feat: school website scraper with keyword detection"
```

---

## Task 14: Ingest — AOM job board

**Files:**
- Create: `job-market-engine/ingest/aom.py`

The AOM scraper uses Playwright for login + scraping. Tests mock Playwright rather than running a real browser.

- [ ] **Step 1: Write the failing test**

Create `job-market-engine/tests/test_ingest_aom.py`:

```python
from unittest.mock import patch, MagicMock, AsyncMock
import seed as seed_module
import models
from ingest import aom

def test_aom_inserts_matched_posting(db):
    seed_module.run(db)
    fake_postings = [
        {
            'school_name': 'Harvard Business School',
            'url': 'https://aom.org/jobs/12345',
            'title': 'Assistant Professor of Strategy',
            'deadline': '2025-11-01',
            'salary': None,
            'city': 'Boston',
            'state': 'MA',
        }
    ]
    with patch.object(aom, '_scrape_postings', return_value=fake_postings):
        result = aom.run(db, username='u', password='p')
    assert result['inserted'] == 1
    postings = models.get_job_postings(db, mode='full')
    assert postings[0]['source'] == 'aom'

def test_aom_skips_unmatched_school(db):
    seed_module.run(db)
    fake_postings = [
        {
            'school_name': 'Unknown University',
            'url': 'https://aom.org/jobs/99999',
            'title': 'Assistant Professor',
            'deadline': None,
            'salary': None,
            'city': None,
            'state': None,
        }
    ]
    with patch.object(aom, '_scrape_postings', return_value=fake_postings):
        result = aom.run(db, username='u', password='p')
    assert result['inserted'] == 0
    assert result['skipped_unknown'] == 1
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
pytest tests/test_ingest_aom.py -v
```

Expected: `FAILED` — `ImportError`

- [ ] **Step 3: Implement ingest/aom.py**

```python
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
                'school_name': '',  # extracted from detail page below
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
                # Heuristic: first line often has institution name
                lines = [l.strip() for l in content.split('\n') if l.strip()]
                posting['school_name'] = lines[0] if lines else ''
                # Look for deadline in text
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
        existing_count = len(models.get_job_postings(db_path, mode='full'))
        models.upsert_job_posting(db_path,
            school_id=school['id'],
            url=p['url'],
            source='aom',
            deadline=p.get('deadline'),
            salary_range=p.get('salary'),
            location_city=p.get('city') or school['city'],
            location_state=p.get('state') or school['state'])
        if len(models.get_job_postings(db_path, mode='full')) > existing_count:
            inserted += 1
        else:
            skipped_dup += 1
    return {'inserted': inserted, 'skipped_unknown': skipped_unknown, 'skipped_dup': skipped_dup}
```

Save to `job-market-engine/ingest/aom.py`.

- [ ] **Step 4: Run tests to verify they pass**

```bash
pytest tests/test_ingest_aom.py -v
```

Expected: both tests `PASSED`

- [ ] **Step 5: Commit**

```bash
git add ingest/aom.py tests/test_ingest_aom.py
git commit -m "feat: AOM job board scraper with Playwright login"
```

---

## Task 15: sync.py + macOS notification

**Files:**
- Create: `job-market-engine/sync.py`

- [ ] **Step 1: Write the failing test**

Create `job-market-engine/tests/test_sync.py`:

```python
from unittest.mock import patch
import seed as seed_module
import sync

def test_sync_returns_counts(db):
    seed_module.run(db)
    config = {
        'google_sheet_csv_url': 'https://fake.com/sheet.csv',
        'school_websites': {},
        'aom_username': 'u',
        'aom_password': 'p',
    }
    with patch('ingest.google_sheet.run', return_value={'inserted': 2, 'skipped_unknown': 1, 'skipped_dup': 0}), \
         patch('ingest.school_websites.run', return_value={'inserted': 1, 'errors': 0}), \
         patch('ingest.aom.run', return_value={'inserted': 0, 'skipped_unknown': 0, 'skipped_dup': 0}), \
         patch('sync._notify') as mock_notify:
        result = sync.run_sync(db, config)
    assert result['google_sheet']['inserted'] == 2
    assert result['school_websites']['inserted'] == 1
    mock_notify.assert_called_once()
    notification_msg = mock_notify.call_args[0][0]
    assert '3 new' in notification_msg
```

- [ ] **Step 2: Run test to verify it fails**

```bash
pytest tests/test_sync.py -v
```

Expected: `FAILED` — `ModuleNotFoundError: No module named 'sync'`

- [ ] **Step 3: Implement sync.py**

```python
import json
import os
import subprocess
from dotenv import load_dotenv
from ingest import google_sheet, school_websites, aom

load_dotenv()


def _notify(message: str) -> None:
    """Send a macOS desktop notification."""
    script = f'display notification "{message}" with title "Job Market Engine"'
    try:
        subprocess.run(['osascript', '-e', script], check=False, timeout=5)
    except Exception:
        pass  # Non-critical — just log


def run_sync(db_path: str, config: dict) -> dict:
    results = {}
    results['google_sheet'] = google_sheet.run(
        db_path, config['google_sheet_csv_url'])
    results['school_websites'] = school_websites.run(
        db_path, config.get('school_websites', {}))
    username = config.get('aom_username') or os.getenv('AOM_USERNAME', '')
    password = config.get('aom_password') or os.getenv('AOM_PASSWORD', '')
    if username and password:
        results['aom'] = aom.run(db_path, username, password)
    else:
        results['aom'] = {'inserted': 0, 'skipped': 0, 'error': 'no credentials'}

    total_new = sum(r.get('inserted', 0) for r in results.values())
    sources = [s for s, r in results.items() if r.get('inserted', 0) > 0]
    msg = (f"{total_new} new posting{'s' if total_new != 1 else ''} found"
           f" via {', '.join(sources)}" if sources else "No new postings found")
    _notify(msg)
    return results


if __name__ == '__main__':
    config = json.load(open('config.json'))
    db_path = os.path.expanduser(config['db_path'])
    print(run_sync(db_path, config))
```

Save to `job-market-engine/sync.py`.

- [ ] **Step 4: Run test to verify it passes**

```bash
pytest tests/test_sync.py -v
```

Expected: `PASSED`

- [ ] **Step 5: Run full test suite**

```bash
pytest tests/ -v
```

Expected: all tests `PASSED`

- [ ] **Step 6: Commit**

```bash
git add sync.py tests/test_sync.py
git commit -m "feat: sync.py orchestrator with macOS desktop notification"
```

---

## Task 16: LaunchAgent + setup verification

**Files:**
- Create: `job-market-engine/com.kylemccullers.jobmarket.plist`

- [ ] **Step 1: Write the LaunchAgent plist**

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.kylemccullers.jobmarket</string>

  <!-- Start Flask server on login -->
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>/Users/km-home/University of Michigan Dropbox/Kyle McCullers/Job Market Preparation/Ranking Tool/job-market-engine/app.py</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/tmp/jobmarket-flask.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/jobmarket-flask.err</string>
</dict>
</plist>
```

Save to `job-market-engine/com.kylemccullers.jobmarket.plist`.

- [ ] **Step 2: Write the daily sync LaunchAgent plist**

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.kylemccullers.jobmarket.sync</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>/Users/km-home/University of Michigan Dropbox/Kyle McCullers/Job Market Preparation/Ranking Tool/job-market-engine/sync.py</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>8</integer>
    <key>Minute</key>
    <integer>0</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>/tmp/jobmarket-sync.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/jobmarket-sync.err</string>
</dict>
</plist>
```

Save to `job-market-engine/com.kylemccullers.jobmarket.sync.plist`.

- [ ] **Step 3: Verify end-to-end setup**

```bash
# From job-market-engine directory:
mkdir -p ~/Dropbox/job-market
python seed.py
python app.py &
```

Open `http://localhost:5050` in browser. Verify:
- Nav bar shows all four tabs
- Ranking tab shows 60 schools in a list
- Cities tab shows all cities with toggles

- [ ] **Step 4: Register LaunchAgents**

```bash
cp com.kylemccullers.jobmarket.plist ~/Library/LaunchAgents/
cp com.kylemccullers.jobmarket.sync.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.kylemccullers.jobmarket.plist
launchctl load ~/Library/LaunchAgents/com.kylemccullers.jobmarket.sync.plist
```

- [ ] **Step 5: Final commit**

```bash
git add com.kylemccullers.jobmarket.plist com.kylemccullers.jobmarket.sync.plist
git commit -m "feat: LaunchAgent plists for Flask server and daily sync"
```

---

## Self-Review Checklist

- [x] **Spec §3 (data model)** — all 6 tables created in Task 2; all columns present
- [x] **Spec §4 (ranking engine)** — criteria scoring in Task 8, pairwise in Task 6
- [x] **Spec §5a (Google Sheet)** — Task 12; configurable URL, fuzzy matching, dedup
- [x] **Spec §5b (school websites)** — Task 13; keyword list includes all required terms
- [x] **Spec §5c (AOM)** — Task 14; no subject filtering, Playwright login
- [x] **Spec §6a–6d (all four views)** — Tasks 8–11
- [x] **Spec §7 (setup)** — Task 16; seed.py, pip install, LaunchAgent
- [x] **Spec §9 (status workflow)** — all 6 statuses defined in models.py VALID_STATUSES and all templates
- [x] **Spec §10 (soft launch)** — mode='soft' filters to rank ≤ 10 in models.get_job_postings
- [x] **Notifications** — Task 15; osascript notification with new posting count
- [x] **Dedup fallback** — upsert_job_posting uses url fallback when deadline is null (Task 4)
- [x] **AOM URL dedup** — upsert handles by url match when deadline is null (covers AOM case)
- [x] **Port 5050** — set in config.json Task 1, used in app.py
- [x] **DB in Dropbox** — ~/Dropbox/job-market/rankings.db in config.json
- [x] **Type consistency** — `_match_school` imported from google_sheet into aom.py; all function signatures consistent across tasks
