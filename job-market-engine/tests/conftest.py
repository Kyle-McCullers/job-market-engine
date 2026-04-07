import pytest
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

@pytest.fixture
def db(tmp_path):
    """In-memory SQLite DB for tests."""
    import database
    db_path = str(tmp_path / "test.db")
    database.init_db(db_path)
    return db_path

@pytest.fixture
def app_client(db):
    import seed as seed_module
    seed_module.run(db)
    import app as app_module
    flask_app = app_module.create_app(db)
    flask_app.config['TESTING'] = True
    with flask_app.test_client() as client:
        yield client
