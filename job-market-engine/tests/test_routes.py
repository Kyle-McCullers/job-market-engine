import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

def test_root_redirects_to_jobs(app_client):
    resp = app_client.get('/')
    assert resp.status_code == 302
    assert '/jobs' in resp.headers['Location']

def test_jobs_page_returns_200(app_client):
    resp = app_client.get('/jobs')
    assert resp.status_code == 200

def test_ranking_page_returns_200(app_client):
    resp = app_client.get('/ranking')
    assert resp.status_code == 200

def test_cities_page_returns_200(app_client):
    resp = app_client.get('/cities')
    assert resp.status_code == 200

def test_tracker_page_returns_200(app_client):
    resp = app_client.get('/tracker')
    assert resp.status_code == 200

import models, ranking as ranking_module

def test_api_update_criteria(app_client, db):
    schools = models.get_all_schools(db)
    school_id = schools[0]['id']
    resp = app_client.post(f'/api/schools/{school_id}/criteria',
        json={'research_prestige': 9, 'geo_desirability': 8,
              'salary_col': 7, 'teaching_load': 8, 'phd_quality': 9})
    assert resp.status_code == 200
    criteria = models.get_criteria(db, school_id)
    assert criteria['research_prestige'] == 9

def test_api_update_weights_recalculates(app_client, db):
    resp = app_client.post('/api/criteria-weights',
        json={'research_prestige': 0.50, 'geo_desirability': 0.20,
              'salary_col': 0.15, 'teaching_load': 0.10, 'phd_quality': 0.05})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['status'] == 'ok'

def test_api_pairwise_start(app_client, db):
    ranking_module.update_all_rankings(db)
    resp = app_client.post('/api/pairwise/start')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['type'] in ('comparison', 'complete')

def test_api_pairwise_record(app_client, db):
    ranking_module.update_all_rankings(db)
    start = app_client.post('/api/pairwise/start').get_json()
    assert start['type'] == 'comparison', f"Expected comparison but got: {start['type']}"
    resp = app_client.post('/api/pairwise/record', json={
        'session_id': start['session_id'],
        'a_id': start['school_a']['id'],
        'b_id': start['school_b']['id'],
        'winner_id': start['school_a']['id']
    })
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['type'] in ('comparison', 'complete')

# ── Task 9: Job Board ─────────────────────────────────────────────────────

def test_api_jobs_soft_mode(app_client, db):
    resp = app_client.get('/api/jobs?mode=soft')
    assert resp.status_code == 200
    data = resp.get_json()
    assert isinstance(data, list)

def test_api_jobs_full_mode(app_client, db):
    resp = app_client.get('/api/jobs?mode=full')
    assert resp.status_code == 200

def test_api_update_job_status(app_client, db):
    school = models.get_school_by_name(db, "Harvard Business School")
    pid, _ = models.upsert_job_posting(db, school_id=school['id'],
        url="https://example.com/job/99", source="manual",
        deadline="2025-11-01", salary_range=None,
        location_city="Boston", location_state="MA")
    resp = app_client.post(f'/api/jobs/{pid}/status', json={'status': 'applying'})
    assert resp.status_code == 200
    postings = models.get_job_postings(db, mode='full')
    posting = next(p for p in postings if p['id'] == pid)
    assert posting['status'] == 'applying'

# ── Task 10: City Filter ──────────────────────────────────────────────────

def test_api_city_toggle(app_client, db):
    resp = app_client.post('/api/cities/Boston/toggle', json={'excluded': True})
    assert resp.status_code == 200
    cities = models.get_cities(db)
    boston = next(c for c in cities if c['city'] == 'Boston')
    assert boston['excluded'] == 1

# ── Task 11: Application Tracker ─────────────────────────────────────────

def test_tracker_shows_status_counts(app_client, db):
    resp = app_client.get('/tracker')
    assert resp.status_code == 200
    assert b'Watching' in resp.data or b'watching' in resp.data
