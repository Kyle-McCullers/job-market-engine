import json
import os
import subprocess
from dotenv import load_dotenv
from ingest import google_sheet, school_websites, aom

load_dotenv()

_HERE = os.path.dirname(os.path.abspath(__file__))


def _notify(message: str) -> None:
    """Send a macOS desktop notification."""
    script = f'display notification "{message}" with title "Job Market Engine"'
    try:
        subprocess.run(['osascript', '-e', script], check=False, timeout=5)
    except Exception:
        pass  # Non-critical


def run_sync(db_path: str, config: dict) -> dict:
    results = {}
    results['google_sheet'] = google_sheet.run(
        db_path, config['google_sheet_csv_url'])
    if config.get('jobs_wiki_csv_url'):
        results['jobs_wiki'] = google_sheet.run_wiki(
            db_path, config['jobs_wiki_csv_url'], config['jobs_wiki_sheet_url'])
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
    if sources:
        msg = f"{total_new} new posting{'s' if total_new != 1 else ''} found via {', '.join(sources)}"
    else:
        msg = "No new postings found"
    _notify(msg)
    return results


if __name__ == '__main__':
    config = json.load(open(os.path.join(_HERE, 'config.json')))
    db_path = os.path.expanduser(config['db_path'])
    print(run_sync(db_path, config))
