import json
import sqlite3
from typing import Optional
import database

VALID_STATUSES = ('watching', 'applying', 'submitted', 'interviewing', 'offer', 'rejected')
VALID_TRIAGE = ('needs_decision', 'applying', 'strategic', 'maybe', 'skip')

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

def upsert_job_posting(db_path: str, *, source: str,
                       school_id: Optional[int] = None,
                       raw_school_name: Optional[str] = None,
                       url: Optional[str] = None,
                       apply_link: Optional[str] = None,
                       post_date: Optional[str] = None,
                       deadline: Optional[str] = None,
                       salary_range: Optional[str] = None,
                       location_city: Optional[str] = None,
                       location_state: Optional[str] = None,
                       rank_level: Optional[str] = None,
                       area: Optional[str] = None,
                       region: Optional[str] = None,
                       triage_decision: Optional[str] = None) -> tuple[int, bool]:
    """Insert posting if not duplicate, else refresh sheet-sourced fields.

    Dedup keys, in priority order:
      1. apply_link (per-job Interfolio/AJO link from the sheet)
      2. (raw_school_name + deadline)
      3. (school_id + deadline) when school matched
      4. url (sheet tab) — last resort
    Returns (posting_id, is_new).
    """
    conn = database.get_conn(db_path)
    existing = None
    # Only dedup on apply_link if it looks like a URL (Google CSV export loses
    # hyperlinks → the column sometimes contains display text that collides).
    if apply_link and apply_link.startswith('http'):
        existing = _row(conn, "SELECT id FROM job_postings WHERE apply_link=?", (apply_link,))
    if not existing and raw_school_name:
        existing = _row(conn, """
            SELECT id FROM job_postings
            WHERE raw_school_name = ?
              AND COALESCE(deadline,'')   = COALESCE(?,'')
              AND COALESCE(rank_level,'') = COALESCE(?,'')
              AND COALESCE(area,'')       = COALESCE(?,'')
        """, (raw_school_name, deadline, rank_level, area))
    # Fallback for sources like school_websites that don't set raw_school_name:
    # dedup on (school_id, source, url).
    if not existing and school_id and url:
        existing = _row(conn, """
            SELECT id FROM job_postings
            WHERE school_id = ? AND source = ? AND url = ?
        """, (school_id, source, url))

    if existing:
        pid = existing['id']
        # Refresh sheet-derived fields but DO NOT clobber user's triage decision.
        # Also clear removed_from_source in case the row reappeared after being flagged.
        conn.execute("""
            UPDATE job_postings SET
                school_id      = COALESCE(?, school_id),
                raw_school_name= COALESCE(?, raw_school_name),
                apply_link     = COALESCE(?, apply_link),
                post_date      = COALESCE(?, post_date),
                deadline       = COALESCE(?, deadline),
                salary_range   = COALESCE(?, salary_range),
                location_city  = COALESCE(?, location_city),
                location_state = COALESCE(?, location_state),
                rank_level     = COALESCE(?, rank_level),
                area           = COALESCE(?, area),
                region         = COALESCE(?, region),
                removed_from_source = 0,
                source = CASE
                    WHEN source LIKE '%' || ? || '%' THEN source
                    ELSE source || ',' || ?
                END
            WHERE id=?
        """, (school_id, raw_school_name, apply_link, post_date, deadline,
              salary_range, location_city, location_state, rank_level, area,
              region, source, source, pid))
        conn.commit()
        conn.close()
        return (pid, False)

    cur = conn.execute("""
        INSERT INTO job_postings
            (school_id, raw_school_name, url, apply_link, source, post_date,
             deadline, salary_range, location_city, location_state,
             rank_level, area, region, triage_decision)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,COALESCE(?, 'needs_decision'))
    """, (school_id, raw_school_name, url, apply_link, source, post_date,
          deadline, salary_range, location_city, location_state,
          rank_level, area, region, triage_decision))
    pid = cur.lastrowid
    conn.commit()
    conn.close()
    return (pid, True)

def get_job_postings(db_path: str, mode: str = 'all') -> list[dict]:
    """Return job postings with school metadata (LEFT JOIN — unmatched schools allowed).

    Modes:
      'all'        — every posting (default)
      'soft'       — only matched schools ranked top 10 (legacy)
      'full'       — only matched, non-excluded, eligible schools (legacy)
      'triage:<x>' — filter by triage_decision (e.g., 'triage:needs_decision')
    """
    conn = database.get_conn(db_path)
    base = """
        SELECT p.*,
               COALESCE(s.name, p.raw_school_name) AS school_name,
               s.rank as school_rank,
               s.city as school_city,
               s.state as school_state,
               s.eligible as school_eligible
        FROM job_postings p
        LEFT JOIN schools s ON p.school_id = s.id
    """
    if mode == 'soft':
        rows = _rows(conn, base + """
            WHERE s.rank <= 10 AND s.eligible = 1
            ORDER BY s.rank ASC, p.deadline ASC
        """)
    elif mode == 'full':
        rows = _rows(conn, base + """
            WHERE s.city_excluded = 0 AND s.eligible = 1
            ORDER BY s.rank ASC NULLS LAST, p.deadline ASC
        """)
    elif mode.startswith('triage:'):
        decision = mode.split(':', 1)[1]
        rows = _rows(conn, base + """
            WHERE p.triage_decision = ?
            ORDER BY p.deadline ASC NULLS LAST, s.rank ASC NULLS LAST
        """, (decision,))
    else:
        rows = _rows(conn, base + """
            ORDER BY p.deadline ASC NULLS LAST, s.rank ASC NULLS LAST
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

def update_posting_triage(db_path: str, posting_id: int, decision: str) -> None:
    if decision not in VALID_TRIAGE:
        raise ValueError(f"Invalid triage {decision!r}; must be one of {VALID_TRIAGE}")
    conn = database.get_conn(db_path)
    conn.execute("UPDATE job_postings SET triage_decision=? WHERE id=?", (decision, posting_id))
    conn.commit()
    conn.close()


def mark_missing_jobs_wiki_removed(db_path: str, seen_ids: list[int]) -> int:
    """After a Sheet sync, flag any jobs_wiki row whose id was not seen as removed.

    Returns the count of rows newly flagged (were 0, now 1).
    """
    conn = database.get_conn(db_path)
    placeholders = ','.join('?' for _ in seen_ids) or 'NULL'
    params = list(seen_ids) if seen_ids else []
    cur = conn.execute(f"""
        UPDATE job_postings
        SET removed_from_source = 1
        WHERE source LIKE '%jobs_wiki%'
          AND removed_from_source = 0
          AND id NOT IN ({placeholders})
    """, params)
    n = cur.rowcount
    conn.commit()
    conn.close()
    return n


def get_triage_counts(db_path: str) -> dict:
    conn = database.get_conn(db_path)
    rows = _rows(conn,
        "SELECT triage_decision as d, COUNT(*) as n FROM job_postings GROUP BY triage_decision")
    conn.close()
    return {r['d']: r['n'] for r in rows}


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
