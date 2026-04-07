import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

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
    # Use an eligible school so the posting appears in get_job_postings(mode='full')
    school = models.get_school_by_name(db, "Harvard Business School")
    website_config = {school['name']: "https://fake-hbs.edu/jobs"}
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
    school = models.get_school_by_name(db, "Harvard Business School")
    website_config = {school['name']: "https://fake-hbs.edu/jobs"}
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(
            text=FAKE_PAGE_NO_JOB, status_code=200,
            raise_for_status=lambda: None)
        result = school_websites.run(db, website_config)
    assert result['inserted'] == 0
