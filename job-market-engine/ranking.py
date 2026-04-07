"""
ranking.py — Composite score calculation and rank assignment.
"""

import database
import models

DIMS = ('research_prestige', 'geo_desirability', 'salary_col', 'teaching_load', 'phd_quality')


def calculate_composite_score(criteria: dict, weights: dict) -> float:
    """Compute weighted composite score. None criterion values are treated as 0."""
    return sum((criteria.get(d) or 0) * weights[d] for d in DIMS)


def update_all_rankings(db_path: str) -> None:
    """Recompute composite scores and integer ranks for all schools, writing
    results back to the schools table in one transaction.

    Tie-breaking: equal composite scores → lower school_id ranks higher.
    Schools with no criteria row (or all-null criteria) get composite_score=0.0
    and rank after schools with real scores.
    """
    conn = database.get_conn(db_path)

    # Fetch weights (row id=1 is guaranteed by init_db)
    w_row = conn.execute("SELECT * FROM criteria_weights WHERE id=1").fetchone()
    if w_row is None:
        raise RuntimeError("criteria_weights row missing — run init_db first")
    weights = {d: w_row[d] for d in DIMS}

    # Fetch all schools with their criteria (LEFT JOIN so schools without a
    # criteria row are included, with NULL values for all dimension columns)
    rows = conn.execute("""
        SELECT s.id,
               sc.research_prestige,
               sc.geo_desirability,
               sc.salary_col,
               sc.teaching_load,
               sc.phd_quality
        FROM schools s
        LEFT JOIN school_criteria sc ON sc.school_id = s.id
        ORDER BY s.id
    """).fetchall()

    # Compute composite scores
    scored = []
    for row in rows:
        criteria = {d: row[d] for d in DIMS}
        score = calculate_composite_score(criteria, weights)
        scored.append((row['id'], score))

    # Sort: descending score, then ascending school_id for ties
    scored.sort(key=lambda x: (-x[1], x[0]))

    conn.close()

    # Assign ranks and write back in one transaction via models layer
    updates = [(rank + 1, score, sid) for rank, (sid, score) in enumerate(scored)]
    models.bulk_update_rankings(db_path, updates)
