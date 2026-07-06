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
            school_id INTEGER REFERENCES schools(id),
            raw_school_name TEXT,
            url TEXT,
            apply_link TEXT,
            source TEXT NOT NULL,
            post_date TEXT,
            deadline TEXT,
            salary_range TEXT,
            location_city TEXT,
            location_state TEXT,
            rank_level TEXT,
            area TEXT,
            region TEXT,
            status TEXT DEFAULT 'watching',
            triage_decision TEXT DEFAULT 'needs_decision',
            removed_from_source INTEGER DEFAULT 0,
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
    _migrate_job_postings(conn)
    conn.commit()
    conn.close()


def _migrate_job_postings(conn: sqlite3.Connection) -> None:
    """Bring an older job_postings table up to current schema.

    - Adds missing columns (raw_school_name, apply_link, post_date, rank_level,
      area, region, triage_decision) via ALTER TABLE.
    - Rebuilds the table if school_id is still NOT NULL.
    """
    info = conn.execute("PRAGMA table_info(job_postings)").fetchall()
    cols = {r[1] for r in info}
    add_cols = [
        ('raw_school_name', "TEXT"),
        ('apply_link', "TEXT"),
        ('post_date', "TEXT"),
        ('rank_level', "TEXT"),
        ('area', "TEXT"),
        ('region', "TEXT"),
        ('triage_decision', "TEXT DEFAULT 'needs_decision'"),
        ('removed_from_source', "INTEGER DEFAULT 0"),
    ]
    for name, spec in add_cols:
        if name not in cols:
            conn.execute(f"ALTER TABLE job_postings ADD COLUMN {name} {spec}")

    info = conn.execute("PRAGMA table_info(job_postings)").fetchall()
    school_id_col = next(r for r in info if r[1] == 'school_id')
    if school_id_col[3] == 1:  # notnull flag
        conn.executescript("""
            CREATE TABLE job_postings_new (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                school_id INTEGER REFERENCES schools(id),
                raw_school_name TEXT,
                url TEXT,
                apply_link TEXT,
                source TEXT NOT NULL,
                post_date TEXT,
                deadline TEXT,
                salary_range TEXT,
                location_city TEXT,
                location_state TEXT,
                rank_level TEXT,
                area TEXT,
                region TEXT,
                status TEXT DEFAULT 'watching',
                triage_decision TEXT DEFAULT 'needs_decision',
                notes TEXT DEFAULT '',
                first_seen TEXT DEFAULT (date('now'))
            );
            INSERT INTO job_postings_new
                (id, school_id, raw_school_name, url, apply_link, source,
                 post_date, deadline, salary_range, location_city, location_state,
                 rank_level, area, region, status, triage_decision, notes, first_seen)
            SELECT id, school_id, raw_school_name, url, apply_link, source,
                   post_date, deadline, salary_range, location_city, location_state,
                   rank_level, area, region, status, triage_decision, notes, first_seen
            FROM job_postings;
            DROP TABLE job_postings;
            ALTER TABLE job_postings_new RENAME TO job_postings;
        """)
