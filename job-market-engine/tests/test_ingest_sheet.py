import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import textwrap
from unittest.mock import patch, MagicMock
import seed as seed_module
import models
from ingest import google_sheet

SHEET_URL = "https://docs.google.com/spreadsheets/d/fake/edit?gid=0"

SAMPLE_CSV = textwrap.dedent("""\
    rio,Post Date,University,Rank,Start Date,TT-NTT-PostDoc,Location,Region,Area,Salary,Teaching load,Due Date,Expired?,Link
    1,9/1/2025,Harvard Business School,1,7/1/2026,TT,Boston MA,Northeast,Strategy,"$220,000-260,000",2-2,11/1/2025,,https://hbs.edu/job
    2,9/5/2025,Michigan Ross School of Business,5,7/1/2026,TT,Ann Arbor MI,Midwest,Entrepreneurship,TBD,2-2,10/15/2025,,
    3,8/1/2025,Unknown School XYZ,99,7/1/2026,TT,Somewhere,West,OB,,,,,
    4,7/1/2025,Stanford Graduate School of Business,2,7/1/2026,TT,Stanford CA,West,OB,,2-2,10/1/2025,yes,
""")

def test_parse_sheet_inserts_known_schools(db):
    seed_module.run(db)
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=SAMPLE_CSV, raise_for_status=lambda: None)
        result = google_sheet.run(db, "https://fake-sheet-url/export?format=csv", SHEET_URL)
    # Harvard and Michigan Ross recognized; Stanford expired (skipped); Unknown skipped
    assert result['inserted'] == 2
    assert result['skipped_unknown'] == 1
    assert result['skipped_expired'] == 1
    # get_job_postings(mode='full') filters eligible=1; Michigan Ross is eligible=0
    postings = models.get_job_postings(db, mode='full')
    assert len(postings) == 1

def test_parse_sheet_deduplicates(db):
    seed_module.run(db)
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=SAMPLE_CSV, raise_for_status=lambda: None)
        google_sheet.run(db, "https://fake-sheet-url/export?format=csv", SHEET_URL)
        result2 = google_sheet.run(db, "https://fake-sheet-url/export?format=csv", SHEET_URL)
    assert result2['inserted'] == 0
    assert len(models.get_job_postings(db, mode='full')) == 1

def test_fuzzy_name_match(db):
    seed_module.run(db)
    # 14 columns: rio,Post Date,University,Rank,Start Date,TT-NTT-PostDoc,Location,Region,Area,Salary,Teaching load,Due Date,Expired?,Link
    csv = "rio,Post Date,University,Rank,Start Date,TT-NTT-PostDoc,Location,Region,Area,Salary,Teaching load,Due Date,Expired?,Link\n1,9/1/2025,Harvard,1,,,,,,,2-2,11/1/2025,,\n"
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=csv, raise_for_status=lambda: None)
        result = google_sheet.run(db, "https://fake-sheet-url/export?format=csv", SHEET_URL)
    assert result['inserted'] == 1

def test_deadline_date_parsing(db):
    seed_module.run(db)
    csv = "rio,Post Date,University,Rank,Start Date,TT-NTT-PostDoc,Location,Region,Area,Salary,Teaching load,Due Date,Expired?,Link\n1,9/1/2025,Harvard Business School,1,,,,,,,2-2,11/15/2025,,\n"
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=csv, raise_for_status=lambda: None)
        google_sheet.run(db, "https://fake-sheet-url/export?format=csv", SHEET_URL)
    postings = models.get_job_postings(db, mode='full')
    assert postings[0]['deadline'] == '2025-11-15'

def test_posting_url_is_sheet_url(db):
    seed_module.run(db)
    csv = "rio,Post Date,University,Rank,Start Date,TT-NTT-PostDoc,Location,Region,Area,Salary,Teaching load,Due Date,Expired?,Link\n1,9/1/2025,Harvard Business School,1,,,,,,,2-2,,,\n"
    with patch('requests.get') as mock_get:
        mock_get.return_value = MagicMock(text=csv, raise_for_status=lambda: None)
        google_sheet.run(db, "https://fake-sheet-url/export?format=csv", SHEET_URL)
    postings = models.get_job_postings(db, mode='full')
    assert postings[0]['url'] == SHEET_URL
