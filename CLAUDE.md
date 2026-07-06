# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Repo Is

Two things live here:

1. **Legacy HTML ranker** — standalone client-side pairwise comparison tools (the `*.html` files at the root). No build process; open directly in browser.

2. **Job Market Ranking Engine** (`job-market-engine/`) — a Flask+SQLite local web app currently under active construction. This is the main active project.

---

## Job Market Ranking Engine

### Purpose
Maintains a persistent, personalized ranking of 60 business schools and surfaces academic job postings sorted by that ranking as they appear. Kyle applies to his top-10-ranked schools in fall 2026 (soft launch), expanding to full list if needed.

### Running It
```bash
cd job-market-engine
source venv/bin/activate
python app.py          # starts Flask at localhost:5050
python seed.py         # one-time: seeds 60 schools into DB
python sync.py         # manual sync (also runs daily via LaunchAgent)
pytest tests/ -v       # run all tests
```

### Architecture
- **`database.py`** — `get_conn()` + `init_db()`. All 6 tables defined here. Only place with SQL DDL.
- **`models.py`** — All DB read/write. No SQL outside this file. No ORM.
- **`ranking.py`** — Composite score math + memoized merge sort pairwise engine.
- **`sync.py`** — Orchestrates daily ingestion from 3 sources; sends macOS notification.
- **`ingest/google_sheet.py`** — CSV fetch + fuzzy school name matching.
- **`ingest/school_websites.py`** — BeautifulSoup scraper with keyword detection.
- **`ingest/aom.py`** — Playwright AOM login + full job board scrape.
- **`app.py`** — Flask factory (`create_app(db_path)`). All routes registered here.
- **`templates/`** — Jinja2 templates extending `base.html` (dark theme nav shell).
- **`seed/schools.py`** — 60 schools as JSON. Source of truth for school data.

### Database
Lives at `~/Dropbox/job-market/rankings.db` (Dropbox auto-backup). Schema: `schools`, `school_criteria`, `criteria_weights`, `job_postings`, `pairwise_sessions`, `pairwise_comparisons`.

### Key Domain Rules
- **Michigan Ross (`eligible=0`)** — Kyle cannot apply there (PhD institution). Both job board modes filter `eligible=1` only.
- **`eligible` field** — General flag for schools Kyle cannot apply to. Default `1` (eligible).
- **`carnegie_class`** — R1/R2/null. European schools and Babson use null (not the string "N/A").
- **Soft Launch** — Job board filtered to rank ≤ 10 + eligible=1. Fall 2026 plan.
- **Full Search** — All eligible, non-city-excluded schools.
- **Pairwise engine** — Memoized merge sort. State = list of `(a_id, b_id, winner_id)` tuples in DB. Resumable by replaying comparisons.

### Implementation Status (as of 2026-04-27)
All 16 tasks complete. Engine is live.

| Task | Status |
|------|--------|
| 1–16: All tasks | ✅ Done |

**Live setup:**
- DB seeded: `~/Dropbox/job-market/rankings.db`
- Flask server: running via LaunchAgent (auto-starts on login), `localhost:5050`
- Daily sync: LaunchAgent fires at 8am, runs `sync.py` (Google Sheet + school websites + AOM)
- AOM credentials: need `job-market-engine/.env` with `AOM_USERNAME` and `AOM_PASSWORD`

---

## Legacy HTML Ranker

- `business_school_ranker_enhanced.html` — most feature-complete (tier/region filtering, pairwise)
- `business_school_ranker.html` — basic single-flow version
- `*_1.html` — earlier backup variants

These are superseded by the engine but kept as reference for the pairwise UI pattern.

---

## Specs & Plans
- `docs/superpowers/specs/2026-04-07-job-market-ranking-engine-design.md`
- `docs/superpowers/plans/2026-04-07-job-market-ranking-engine.md`
