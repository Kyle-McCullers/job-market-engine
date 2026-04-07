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
