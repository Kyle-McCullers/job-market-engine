import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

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
    # Both Harvard and Michigan Ross are recognized schools — both get inserted into DB
    assert result['inserted'] == 2
    assert result['skipped_unknown'] == 1
    # get_job_postings(mode='full') filters eligible=1; Michigan Ross is eligible=0
    # so only Harvard appears in the filtered view
    postings = models.get_job_postings(db, mode='full')
    assert len(postings) == 1

def test_parse_sheet_deduplicates(db):
    seed_module.run(db)
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=SAMPLE_CSV, raise_for_status=lambda: None)
        google_sheet.run(db, "https://fake-sheet-url/export?format=csv")
        result2 = google_sheet.run(db, "https://fake-sheet-url/export?format=csv")
    assert result2['inserted'] == 0
    # Only Harvard (eligible=1) shows in full mode; Michigan Ross (eligible=0) filtered out
    assert len(models.get_job_postings(db, mode='full')) == 1

def test_fuzzy_name_match(db):
    seed_module.run(db)
    csv = "Institution,Position,Area,Deadline,Salary,City,State,URL\nHarvard,Assistant Professor,Strategy,2025-11-01,,,MA,https://x.com\n"
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=csv, raise_for_status=lambda: None)
        result = google_sheet.run(db, "https://fake-sheet-url/export?format=csv")
    assert result['inserted'] == 1
