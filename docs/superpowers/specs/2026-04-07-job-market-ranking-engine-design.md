# Job Market Ranking Engine — Design Spec

**Date:** 2026-04-07  
**Author:** Kyle McCullers  
**Status:** Approved for implementation

---

## 1. Purpose

A local web application that maintains a persistent, personalized ranking of ~60 business schools and surfaces relevant job postings against that ranking as they appear. When a school posts a job, the tool immediately shows where it sits in Kyle's preference order — no manual lookup, no second-guessing.

---

## 2. Architecture Overview

A lightweight Flask web app running locally on a Mac (auto-started via LaunchAgent). A SQLite database stores all state. A separate sync script runs daily, ingesting job postings from three sources. The frontend is served by Flask at `localhost:5050` and accessed via browser.

```
Data Sources          Core (SQLite)         Frontend
─────────────         ─────────────         ─────────────
Google Sheet CSV ──→                        Ranking Engine
School Websites ──→   rankings.db    ──→   Job Board
AOM Job Board   ──→                        City Filter
                      (in Dropbox)          Applications
        ↑
  LaunchAgent daily sync
```

The database file lives at `~/Dropbox/job-market/rankings.db` for automatic Dropbox backup.

---

## 3. Data Model

### `schools`
| Column | Type | Notes |
|---|---|---|
| id | INT PK | |
| name | TEXT | e.g. "Michigan Ross" |
| city | TEXT | |
| state | TEXT | |
| tier | TEXT | Elite / Top / Strong / Solid |
| region | TEXT | Northeast / Midwest / South / West / Europe |
| carnegie_class | TEXT | R1 / R2 / N/A (European/standalone schools) |
| rank | INT | Kyle's final preference rank (set by ranking engine) |
| composite_score | REAL | Weighted sum of criteria scores |
| city_excluded | BOOL | Dynamic city toggle; default false |

### `school_criteria`
One row per school. Scores are 1–10 integers entered by Kyle.

| Column | Type | Notes |
|---|---|---|
| school_id | INT FK | |
| research_prestige | INT | Includes openness to sociological/qualitative approaches |
| geo_desirability | INT | Kyle's personal city preference |
| salary_col | INT | COL-adjusted compensation estimate |
| teaching_load | INT | 10 = lightest load |
| phd_quality | INT | |

### `criteria_weights`
Single config row. Weights must sum to 1.0. Editable in the Ranking Engine UI.

| Column | Type | Default |
|---|---|---|
| research_prestige | REAL | 0.40 |
| geo_desirability | REAL | 0.25 |
| salary_col | REAL | 0.15 |
| teaching_load | REAL | 0.10 |
| phd_quality | REAL | 0.10 |

### `job_postings`
| Column | Type | Notes |
|---|---|---|
| id | INT PK | |
| school_id | INT FK | |
| url | TEXT | Link to posting |
| source | TEXT | google_sheet / aom / school_website / manual |
| deadline | DATE | Nullable |
| salary_range | TEXT | Nullable; raw string as found |
| location_city | TEXT | May differ from school city |
| location_state | TEXT | |
| status | TEXT | watching / applying / submitted / interviewing / offer / rejected |
| notes | TEXT | Freeform |
| first_seen | DATE | Date first ingested |

Deduplication: matched on `(school_id, deadline)` when deadline is present; falls back to `url` when deadline is null. If the same posting is found via multiple sources, the first-seen record is kept and `source` is updated to reflect all sources found.

---

## 4. Ranking Engine

### Phase 1 — Criteria scoring (setup, done once)
Kyle enters 1–10 scores for each of the 5 criteria for all 60 schools. The UI presents schools in a spreadsheet-style grid: rows = schools, columns = criteria, editable inline. A "Recalculate" button recomputes `composite_score` for all schools using the current `criteria_weights`.

### Phase 2 — Pairwise tune-up (top 20 only)
After criteria scoring, Kyle runs pairwise comparisons on the top 20 schools by composite score. The UI reuses the merge sort comparison pattern from the existing `business_school_ranker_enhanced.html`. Each comparison result adjusts `rank` for the affected schools. The pairwise session can be exited and resumed at any time; the merge sort state (pending comparison pairs and already-resolved sublists) is serialized to the database so progress survives a page reload or app restart.

### Phase 3 — Persistent ranking
`rank` is stored on each school row. It is the authoritative preference order. When a job posting is ingested, it inherits its school's current `rank` automatically — no extra step needed.

### Ongoing updates
Kyle can re-enter criteria scores or re-run pairwise comparisons at any time. Rank updates propagate immediately to all associated postings.

---

## 5. Job Ingestion Pipeline

A Python script (`sync.py`) runs daily via LaunchAgent. It executes three tasks in sequence.

### 5a. Google Sheet
- Sheet URL is stored in a configurable settings file (`config.json`), not hardcoded
- When the new sheet is released (expected June 2026), update the URL in `config.json`
- Fetch via CSV export: `https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid=0`
- Parse rows, match school name to `schools` table (fuzzy match with manual override mapping for name variations)
- Insert new postings; skip rows already in DB (matched on school_id + deadline)

### 5b. School websites
- Curated list of faculty hiring pages for all 60 schools, stored in `config.json`
- Scraped with `requests` + `BeautifulSoup`; `playwright` used for JS-rendered pages
- Keyword filter: "assistant professor", "strategy", "entrepreneurship", "management", "organizational behavior", "OB"
- Match found page text to school → insert posting with `source = school_website`

### 5c. AOM job board
- Login with Kyle's AOM credentials (stored in `.env`, not committed to version control)
- Scrape all current postings — no subject-area filtering
- Deduplication key: AOM posting URL (stable per listing)
- Insert new postings; skip existing

### Notifications
On completion, `sync.py` sends a macOS desktop notification (`osascript`) listing how many new postings were found and from which sources.

---

## 6. Frontend Views

All views are served by Flask at `localhost:PORT`. Navigation is a persistent top tab bar.

### 6a. Ranking Engine
- Left panel: criteria weight sliders (live-updating, must sum to 100%)
- Right panel: ranked list of all 60 schools showing rank, name, composite score, city
- Top 20 schools are clickable to launch a pairwise comparison session
- "Recalculate Rankings" button recomputes composite scores and re-sorts

### 6b. Job Board
- Mode toggle: **Soft Launch** (top 10 schools only) vs. **Full Search** (all schools minus excluded cities)
- Postings sorted by school rank (ascending)
- Each posting card shows: rank badge, school name, status badge, deadline, city/state, salary, source, link
- Deadlines within 14 days shown with orange warning indicator
- "Last synced" timestamp shown; manual "Sync Now" button available
- Status badge is clickable to advance through the workflow stages inline

### 6c. City Filter
- Grid of all cities represented in the schools table
- Each city shows a toggle (on/off) and a count of affected schools
- Toggling a city sets `city_excluded = true` on all schools in that city
- Excluded cities are grayed out with strikethrough
- Footer shows total excluded cities and hidden school count
- City exclusions only affect Full Search mode; Soft Launch is unaffected

### 6d. Application Tracker
- Summary row: counts by status (Watching / Applying / Submitted / Interviewing)
- Detail table: rank, school, deadline, salary, status, notes
- Notes field is editable inline
- Status is editable inline via dropdown

---

## 7. Setup (One-Time)

1. Install dependencies: `pip install flask beautifulsoup4 requests playwright && playwright install chromium`
2. Create `~/Dropbox/job-market/` directory; this is where `rankings.db` will live
3. Copy `.env.example` to `.env` and fill in AOM credentials
4. Run seed script: `python seed.py` — loads all 60 schools with blank criteria scores
5. Register LaunchAgent: `cp com.kylemccullers.jobmarket.plist ~/Library/LaunchAgents/ && launchctl load ~/Library/LaunchAgents/com.kylemccullers.jobmarket.plist`
6. Open `localhost:5050` → enter criteria scores for all 60 schools → run pairwise on top 20

---

## 8. School Seed Data

60 schools total: 50 US + 10 European, matching the existing `business_school_ranker_enhanced.html` dataset. Tier assignments and regional groupings carry over unchanged from the existing tool.

---

## 9. Application Workflow Stages

```
watching → applying → submitted → interviewing → offer / rejected
```

- **watching** — posting detected, not yet decided to apply
- **applying** — decided to apply, materials in progress
- **submitted** — application sent
- **interviewing** — flyout or first-round scheduled
- **offer / rejected** — terminal states

---

## 10. Soft Launch Logic

For fall 2026, Kyle applies only to top-10-ranked schools that have active postings. If none of the top 10 are hiring, or if the cycle produces no offer, the search expands to Full Search mode (all schools minus excluded cities).

The Soft Launch / Full Search toggle in the Job Board view controls this directly — no separate configuration needed.

---

## 11. Out of Scope

- Multi-user support
- Mobile app
- Email/calendar integration
- Automatic application submission
- European school scraping beyond what appears in the Google Sheet or AOM
