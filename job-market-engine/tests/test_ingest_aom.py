import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from unittest.mock import patch, MagicMock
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
