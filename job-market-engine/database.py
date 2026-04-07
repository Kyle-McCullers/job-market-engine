import sqlite3
import os

def get_conn(db_path: str) -> sqlite3.Connection:
    db_path = os.path.expanduser(db_path)
    parent = os.path.dirname(db_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db(db_path: str) -> None:
    conn = get_conn(db_path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS schools (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL,
            state TEXT NOT NULL,
            tier TEXT NOT NULL,
            region TEXT NOT NULL,
            carnegie_class TEXT,
            rank INTEGER,
            composite_score REAL DEFAULT 0.0,
            city_excluded INTEGER DEFAULT 0,
            eligible INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS school_criteria (
            school_id INTEGER PRIMARY KEY REFERENCES schools(id),
            research_prestige INTEGER DEFAULT 5,
            geo_desirability INTEGER DEFAULT 5,
            salary_col INTEGER DEFAULT 5,
            teaching_load INTEGER DEFAULT 5,
            phd_quality INTEGER DEFAULT 5
        );

        CREATE TABLE IF NOT EXISTS criteria_weights (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            research_prestige REAL DEFAULT 0.40,
            geo_desirability REAL DEFAULT 0.25,
            salary_col REAL DEFAULT 0.15,
            teaching_load REAL DEFAULT 0.10,
            phd_quality REAL DEFAULT 0.10
        );

        INSERT OR IGNORE INTO criteria_weights (id) VALUES (1);

        CREATE TABLE IF NOT EXISTS job_postings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_id INTEGER NOT NULL REFERENCES schools(id),
            url TEXT,
            source TEXT NOT NULL,
            deadline TEXT,
            salary_range TEXT,
            location_city TEXT,
            location_state TEXT,
            status TEXT DEFAULT 'watching',
            notes TEXT DEFAULT '',
            first_seen TEXT DEFAULT (date('now'))
        );

        CREATE TABLE IF NOT EXISTS pairwise_sessions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            school_ids TEXT NOT NULL,
            status TEXT DEFAULT 'active',
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS pairwise_comparisons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL REFERENCES pairwise_sessions(id),
            a_id INTEGER NOT NULL REFERENCES schools(id),
            b_id INTEGER NOT NULL REFERENCES schools(id),
            winner_id INTEGER NOT NULL REFERENCES schools(id),
            UNIQUE(session_id, a_id, b_id)
        );
    """)
    conn.commit()
    conn.close()
