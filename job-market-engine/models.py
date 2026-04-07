import json
import sqlite3
from typing import Optional
import database

VALID_STATUSES = ('watching', 'applying', 'submitted', 'interviewing', 'offer', 'rejected')

def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]

def _row(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None

# ── Schools ──────────────────────────────────────────────────────────────

def get_all_schools(db_path: str) -> list[dict]:
    conn = database.get_conn(db_path)
    rows = _rows(conn, "SELECT * FROM schools ORDER BY rank NULLS LAST, name")
    conn.close()
    return rows

def get_school(db_path: str, school_id: int) -> Optional[dict]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM schools WHERE id = ?", (school_id,))
    conn.close()
    return row

def get_school_by_name(db_path: str, name: str) -> Optional[dict]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM schools WHERE name = ?", (name,))
    conn.close()
    return row

def update_school_rank(db_path: str, school_id: int, rank: int, composite_score: float) -> None:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE schools SET rank=?, composite_score=? WHERE id=?",
                 (rank, composite_score, school_id))
    conn.commit()
    conn.close()

def set_city_excluded(db_path: str, city: str, excluded: bool) -> None:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE schools SET city_excluded=? WHERE city=?", (int(excluded), city))
    conn.commit()
    conn.close()

def get_cities(db_path: str) -> list[dict]:
    conn = database.get_conn(db_path)
    rows = _rows(conn, """
        SELECT city, MAX(state) as state, COUNT(*) as school_count,
               MAX(city_excluded) as excluded
        FROM schools
        GROUP BY city
        ORDER BY city
    """)
    conn.close()
    return rows

# ── Criteria ─────────────────────────────────────────────────────────────

def get_criteria(db_path: str, school_id: int) -> Optional[dict]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM school_criteria WHERE school_id=?", (school_id,))
    conn.close()
    return row

def update_criteria(db_path: str, school_id: int, *, research_prestige: int,
                    geo_desirability: int, salary_col: int,
                    teaching_load: int, phd_quality: int) -> None:
    conn = database.get_conn(db_path)
    conn.execute("""
        INSERT INTO school_criteria
            (school_id, research_prestige, geo_desirability, salary_col, teaching_load, phd_quality)
        VALUES (?,?,?,?,?,?)
        ON CONFLICT(school_id) DO UPDATE SET
            research_prestige=excluded.research_prestige,
            geo_desirability=excluded.geo_desirability,
            salary_col=excluded.salary_col,
            teaching_load=excluded.teaching_load,
            phd_quality=excluded.phd_quality
    """, (school_id, research_prestige, geo_desirability, salary_col, teaching_load, phd_quality))
    conn.commit()
    conn.close()

def get_criteria_weights(db_path: str) -> dict:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM criteria_weights WHERE id=1")
    conn.close()
    return row

def set_criteria_weights(db_path: str, *, research_prestige: float,
                         geo_desirability: float, salary_col: float,
                         teaching_load: float, phd_quality: float) -> None:
    conn = database.get_conn(db_path)
    conn.execute("""
        UPDATE criteria_weights SET
            research_prestige=?, geo_desirability=?, salary_col=?,
            teaching_load=?, phd_quality=?
        WHERE id=1
    """, (research_prestige, geo_desirability, salary_col, teaching_load, phd_quality))
    conn.commit()
    conn.close()

# ── Job Postings ──────────────────────────────────────────────────────────

def upsert_job_posting(db_path: str, *, school_id: int, url: Optional[str],
                       source: str, deadline: Optional[str],
                       salary_range: Optional[str],
                       location_city: Optional[str],
                       location_state: Optional[str]) -> tuple[int, bool]:
    """Insert posting if not duplicate. Returns (posting_id, is_new)."""
    conn = database.get_conn(db_path)
    # Dedup: match on (school_id, deadline) if deadline present, else url
    if deadline:
        existing = _row(conn, """
            SELECT id FROM job_postings WHERE school_id=? AND deadline=?
        """, (school_id, deadline))
    else:
        existing = _row(conn, """
            SELECT id FROM job_postings WHERE url=?
        """, (url,)) if url else None

    if existing:
        pid = existing['id']
        # Update source to reflect multi-source detection
        conn.execute("""
            UPDATE job_postings SET source = source || ',' || ?
            WHERE id=? AND source NOT LIKE '%' || ? || '%'
        """, (source, pid, source))
        conn.commit()
        conn.close()
        return (pid, False)

    cur = conn.execute("""
        INSERT INTO job_postings
            (school_id, url, source, deadline, salary_range, location_city, location_state)
        VALUES (?,?,?,?,?,?,?)
    """, (school_id, url, source, deadline, salary_range, location_city, location_state))
    pid = cur.lastrowid
    conn.commit()
    conn.close()
    return (pid, True)

def get_job_postings(db_path: str, mode: str = 'soft') -> list[dict]:
    """mode='soft': top 10 eligible schools only. mode='full': all non-excluded, eligible schools."""
    conn = database.get_conn(db_path)
    if mode == 'soft':
        rows = _rows(conn, """
            SELECT p.*, s.name as school_name, s.rank as school_rank,
                   s.city as school_city, s.state as school_state
            FROM job_postings p
            JOIN schools s ON p.school_id = s.id
            WHERE s.rank <= 10 AND s.eligible = 1
            ORDER BY s.rank ASC, p.deadline ASC
        """)
    else:
        rows = _rows(conn, """
            SELECT p.*, s.name as school_name, s.rank as school_rank,
                   s.city as school_city, s.state as school_state
            FROM job_postings p
            JOIN schools s ON p.school_id = s.id
            WHERE s.city_excluded = 0 AND s.eligible = 1
            ORDER BY s.rank ASC NULLS LAST, p.deadline ASC
        """)
    conn.close()
    return rows

def update_posting_status(db_path: str, posting_id: int, status: str) -> None:
    if status not in VALID_STATUSES:
        raise ValueError(f"Invalid status {status!r}; must be one of {VALID_STATUSES}")
    conn = database.get_conn(db_path)
    conn.execute("UPDATE job_postings SET status=? WHERE id=?", (status, posting_id))
    conn.commit()
    conn.close()

def update_posting_notes(db_path: str, posting_id: int, notes: str) -> None:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE job_postings SET notes=? WHERE id=?", (notes, posting_id))
    conn.commit()
    conn.close()

def get_last_sync_time(db_path: str) -> Optional[str]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT MAX(first_seen) as last_sync FROM job_postings")
    conn.close()
    return row['last_sync'] if row else None

# ── Pairwise sessions ─────────────────────────────────────────────────────

def create_pairwise_session(db_path: str, school_ids: list[int]) -> int:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE pairwise_sessions SET status='cancelled' WHERE status='active'")
    cur = conn.execute(
        "INSERT INTO pairwise_sessions (school_ids) VALUES (?)",
        (json.dumps(school_ids),)
    )
    sid = cur.lastrowid
    conn.commit()
    conn.close()
    return sid

def get_active_pairwise_session(db_path: str) -> Optional[dict]:
    conn = database.get_conn(db_path)
    row = _row(conn, "SELECT * FROM pairwise_sessions WHERE status='active' ORDER BY id DESC LIMIT 1")
    conn.close()
    if row:
        row['school_ids'] = json.loads(row['school_ids'])
    return row

def get_pairwise_comparisons(db_path: str, session_id: int) -> list[dict]:
    conn = database.get_conn(db_path)
    rows = _rows(conn,
        "SELECT a_id, b_id, winner_id FROM pairwise_comparisons WHERE session_id=?",
        (session_id,))
    conn.close()
    return rows

def save_pairwise_comparison(db_path: str, session_id: int,
                              a_id: int, b_id: int, winner_id: int) -> None:
    conn = database.get_conn(db_path)
    conn.execute("""
        INSERT OR IGNORE INTO pairwise_comparisons (session_id, a_id, b_id, winner_id)
        VALUES (?,?,?,?)
    """, (session_id, a_id, b_id, winner_id))
    conn.commit()
    conn.close()

def bulk_update_rankings(db_path: str, updates: list[tuple[int, float, int]]) -> None:
    """Write composite_score and rank for multiple schools in one transaction.

    updates: list of (rank, composite_score, school_id) tuples
    """
    conn = database.get_conn(db_path)
    conn.executemany(
        "UPDATE schools SET rank=?, composite_score=? WHERE id=?",
        updates
    )
    conn.commit()
    conn.close()

def complete_pairwise_session(db_path: str, session_id: int) -> None:
    conn = database.get_conn(db_path)
    conn.execute("UPDATE pairwise_sessions SET status='complete' WHERE id=?", (session_id,))
    conn.commit()
    conn.close()
