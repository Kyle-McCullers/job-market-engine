import sqlite3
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
