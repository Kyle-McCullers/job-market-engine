import sqlite3

def test_schema_creates_all_tables(db):
    conn = sqlite3.connect(db)
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ).fetchall()}
    conn.close()
    assert tables == {
        'schools', 'school_criteria', 'criteria_weights',
        'job_postings', 'pairwise_sessions', 'pairwise_comparisons'
    }
