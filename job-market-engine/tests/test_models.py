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

import models

def test_get_all_schools_returns_dicts(db):
    import seed as seed_module
    seed_module.run(db)
    schools = models.get_all_schools(db)
    assert len(schools) == 60
    assert 'name' in schools[0]
    assert 'city' in schools[0]
    assert 'rank' in schools[0]

def test_get_school_by_name(db):
    import seed as seed_module
    seed_module.run(db)
    school = models.get_school_by_name(db, "Michigan Ross School of Business")
    assert school is not None
    assert school['city'] == 'Ann Arbor'

def test_michigan_ross_eligible_false(db):
    import seed as seed_module
    seed_module.run(db)
    school = models.get_school_by_name(db, "Michigan Ross School of Business")
    assert school['eligible'] == 0

def test_update_criteria(db):
    import seed as seed_module
    seed_module.run(db)
    schools = models.get_all_schools(db)
    school_id = schools[0]['id']
    models.update_criteria(db, school_id, research_prestige=8, geo_desirability=7,
                           salary_col=6, teaching_load=9, phd_quality=7)
    criteria = models.get_criteria(db, school_id)
    assert criteria['research_prestige'] == 8
    assert criteria['teaching_load'] == 9

def test_get_set_criteria_weights(db):
    import seed as seed_module
    seed_module.run(db)
    weights = models.get_criteria_weights(db)
    assert abs(weights['research_prestige'] - 0.40) < 0.001
    models.set_criteria_weights(db, research_prestige=0.50, geo_desirability=0.20,
                                salary_col=0.15, teaching_load=0.10, phd_quality=0.05)
    weights = models.get_criteria_weights(db)
    assert abs(weights['research_prestige'] - 0.50) < 0.001

def test_upsert_job_posting(db):
    import seed as seed_module
    seed_module.run(db)
    school = models.get_school_by_name(db, "Harvard Business School")
    posting_id, is_new = models.upsert_job_posting(db,
        school_id=school['id'],
        url="https://example.com/job/1",
        source="google_sheet",
        deadline="2025-11-01",
        salary_range="$220-260k",
        location_city="Boston",
        location_state="MA"
    )
    assert posting_id is not None
    assert is_new is True
    # Upsert same posting again — should not create duplicate
    posting_id2, is_new2 = models.upsert_job_posting(db,
        school_id=school['id'],
        url="https://example.com/job/1",
        source="aom",
        deadline="2025-11-01",
        salary_range="$220-260k",
        location_city="Boston",
        location_state="MA"
    )
    assert posting_id2 == posting_id
    assert is_new2 is False
    postings = models.get_job_postings(db, mode='full')
    assert len(postings) == 1

def test_update_posting_status(db):
    import seed as seed_module
    seed_module.run(db)
    school = models.get_school_by_name(db, "Harvard Business School")
    pid, _ = models.upsert_job_posting(db, school_id=school['id'],
        url="https://example.com/job/2", source="manual",
        deadline=None, salary_range=None, location_city=None, location_state=None)
    models.update_posting_status(db, pid, 'applying')
    postings = models.get_job_postings(db, mode='full')
    assert postings[0]['status'] == 'applying'

def test_toggle_city_exclusion(db):
    import seed as seed_module
    seed_module.run(db)
    models.set_city_excluded(db, "Boston", True)
    schools = models.get_all_schools(db)
    boston_schools = [s for s in schools if s['city'] == 'Boston']
    assert all(s['city_excluded'] for s in boston_schools)
    models.set_city_excluded(db, "Boston", False)
    schools = models.get_all_schools(db)
    boston_schools = [s for s in schools if s['city'] == 'Boston']
    assert not any(s['city_excluded'] for s in boston_schools)

def test_get_cities(db):
    import seed as seed_module
    seed_module.run(db)
    cities = models.get_cities(db)
    city_names = [c['city'] for c in cities]
    assert 'Boston' in city_names
    assert 'Ann Arbor' in city_names
    boston = next(c for c in cities if c['city'] == 'Boston')
    assert boston['school_count'] >= 2
