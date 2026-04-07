import sqlite3
import seed as seed_module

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

def test_seed_inserts_60_schools(db):
    seed_module.run(db)
    import sqlite3
    conn = sqlite3.connect(db)
    count = conn.execute("SELECT COUNT(*) FROM schools").fetchone()[0]
    conn.close()
    assert count == 60

def test_seed_inserts_criteria_rows(db):
    seed_module.run(db)
    import sqlite3
    conn = sqlite3.connect(db)
    count = conn.execute("SELECT COUNT(*) FROM school_criteria").fetchone()[0]
    conn.close()
    assert count == 60

def test_seed_is_idempotent(db):
    seed_module.run(db)
    seed_module.run(db)  # second run must not raise or duplicate
    import sqlite3
    conn = sqlite3.connect(db)
    count = conn.execute("SELECT COUNT(*) FROM schools").fetchone()[0]
    conn.close()
    assert count == 60

def test_michigan_ross_is_ineligible(db):
    seed_module.run(db)
    import sqlite3
    conn = sqlite3.connect(db)
    row = conn.execute("SELECT eligible FROM schools WHERE name=?",
                       ("Michigan Ross School of Business",)).fetchone()
    conn.close()
    assert row is not None
    assert row[0] == 0
