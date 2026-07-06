# Job Market Engine

A local, personal dashboard for tracking academic job postings — designed for candidates on the business-school / management / sociology job market. Ingests the [community jobs wiki spreadsheet](https://docs.google.com/spreadsheets/d/1_GJuEMKVgGc6qq3IflXVtq4miDR-p4sQYHQYhHwNveQ) daily, auto-triages postings against rules you define (rank eligibility, geography, elite whitelist), and gives you a triage-queue UI to decide job-by-job whether to apply, apply strategically, defer, or skip.

Built as a Flask + SQLite web app that runs entirely on your own machine. No account, no cloud, no data leaves your computer.

![Triage Queue screenshot placeholder](docs/screenshots/triage-queue.png)

---

## What it does

- **Ingests postings from three sources daily** (via a macOS LaunchAgent that fires at 8am):
  - The community Google Sheet ("jobs wiki")
  - Configurable school career pages (scraped with BeautifulSoup)
  - The Academy of Management job board (requires login)
- **Auto-triages every new posting** into one of five buckets based on your rules:
  - `needs_decision` — you should look at this
  - `strategic` — worth applying to for signaling value (even if you wouldn't take the job)
  - `applying` — actively pursuing
  - `maybe` — defer decision
  - `skip` — rank/region/fit mismatch
- **Detects Sheet removals.** If a posting disappears from the Sheet between syncs, it gets flagged with a `removed` badge (not silently deleted) — so your triage decisions are preserved and you can see when a listing was withdrawn.
- **Handles data-quality noise.** Malformed rows (e.g., someone pastes a URL where a school name should go), duplicate rows, and edge cases in fuzzy school-name matching are all handled.
- **Ranks your target schools with a memoized pairwise engine.** Set weights across five criteria (research prestige, geographic desirability, salary/COL, teaching load, PhD quality), then run a merge-sort–driven pairwise session to fine-tune your top 10.

## Stack

| Layer | Tech |
|---|---|
| Web | Flask, Jinja2, Tailwind CDN, Flowbite |
| Storage | SQLite (single file at `~/Dropbox/job-market/rankings.db` by default) |
| Ingest | requests, BeautifulSoup4, Playwright |
| Auto-run | macOS LaunchAgent (plists included) |

## Getting started

```bash
git clone https://github.com/Kyle-McCullers/job-market-engine.git
cd job-market-engine/job-market-engine
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python seed.py          # one-time: seeds ~60 target schools into SQLite
python app.py           # starts Flask at http://localhost:5050
```

Open **http://localhost:5050/jobs** to see the tracker.

## Configuration

Edit `job-market-engine/config.json`:

```json
{
  "port": 5050,
  "db_path": "~/Dropbox/job-market/rankings.db",
  "google_sheet_csv_url": "https://docs.google.com/.../export?format=csv&gid=...",
  "google_sheet_url": "https://docs.google.com/.../edit?gid=...",
  "school_websites": {
    "Stanford Graduate School of Business": "https://www.gsb.stanford.edu/jobs/faculty-positions/organizational-behavior"
  }
}
```

To use the AOM ingest, create `job-market-engine/.env`:

```bash
AOM_USERNAME=your_aom_email@example.com
AOM_PASSWORD=your_password
```

## Customizing the auto-triage rules

Your triage rules live in `ingest/google_sheet.py`. Edit these to fit your own market strategy:

- `ELITE_INTL_SUBSTRINGS` — schools that count as "strategic apply" outside the US
- `_is_assistant_eligible()` — which rank strings count as eligible for you
- `auto_triage()` — the decision function that combines rank + region + elite

## Editing your target school list

Edit `seed/schools.json` (a list of ~60 schools with city, state, tier, region, Carnegie class). Re-run `python seed.py` to load.

## Running daily via LaunchAgent (macOS)

The plists in the repo (`com.kylemccullers.*`) are the maintainer's — copy, rename, and edit the paths inside them to point to your own repo location, then:

```bash
cp com.example.jobmarket.plist ~/Library/LaunchAgents/com.YOURNAME.jobmarket.plist
cp com.example.jobmarket.sync.plist ~/Library/LaunchAgents/com.YOURNAME.jobmarket.sync.plist
launchctl load ~/Library/LaunchAgents/com.YOURNAME.jobmarket.plist
launchctl load ~/Library/LaunchAgents/com.YOURNAME.jobmarket.sync.plist
```

## Tests

```bash
pytest tests/ -v
```

## Legacy HTML rankers

The repo also contains a set of standalone client-side HTML files at the root (`business_school_ranker*.html`) that were the predecessors to this engine. They're pairwise comparison tools you can open directly in a browser without setting up Python. They don't share data with the Flask app.

## License

MIT.
