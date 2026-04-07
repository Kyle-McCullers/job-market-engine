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


class _NeedComparison(Exception):
    def __init__(self, a_id: int, b_id: int):
        self.a_id = a_id
        self.b_id = b_id


def _merge(left: list, right: list, memo: dict) -> list:
    result, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        key = (min(left[i], right[j]), max(left[i], right[j]))
        if key not in memo:
            raise _NeedComparison(left[i], right[j])
        if memo[key] == left[i]:
            result.append(left[i]); i += 1
        else:
            result.append(right[j]); j += 1
    result.extend(left[i:])
    result.extend(right[j:])
    return result


def _merge_sort(ids: list, memo: dict) -> list:
    if len(ids) <= 1:
        return ids
    mid = len(ids) // 2
    left = _merge_sort(ids[:mid], memo)
    right = _merge_sort(ids[mid:], memo)
    return _merge(left, right, memo)


def _build_memo(comparisons: list[dict]) -> dict:
    return {(min(c['a_id'], c['b_id']), max(c['a_id'], c['b_id'])): c['winner_id']
            for c in comparisons}


def _apply_pairwise_ranks(db_path: str, ordered_ids: list[int],
                           all_schools: list[dict], session_id: int) -> None:
    """Apply ranks 1-20 to pairwise-sorted schools, preserve composite-score ranks for rest."""
    pairwise_set = set(ordered_ids)
    for rank, school_id in enumerate(ordered_ids, start=1):
        school = next(s for s in all_schools if s['id'] == school_id)
        models.update_school_rank(db_path, school_id, rank, school['composite_score'])
    # Shift non-pairwise schools down so their ranks start at 21
    rest = [s for s in all_schools if s['id'] not in pairwise_set]
    rest.sort(key=lambda s: s['composite_score'], reverse=True)
    for i, s in enumerate(rest, start=len(ordered_ids) + 1):
        models.update_school_rank(db_path, s['id'], i, s['composite_score'])
    models.complete_pairwise_session(db_path, session_id)


def start_pairwise_session(db_path: str) -> dict:
    """Start a new pairwise session on the top 20 schools by composite score.
    Returns {'type': 'comparison', 'school_a': {...}, 'school_b': {...}, 'session_id': int}
    or {'type': 'complete'} if only 1 school."""
    schools = models.get_all_schools(db_path)
    top20 = sorted(schools, key=lambda s: s['composite_score'], reverse=True)[:20]
    school_ids = [s['id'] for s in top20]
    session_id = models.create_pairwise_session(db_path, school_ids)
    return _get_next(db_path, session_id, school_ids)


def resume_pairwise_session(db_path: str) -> dict:
    """Resume an active session, or return {'type': 'none'} if no active session."""
    session = models.get_active_pairwise_session(db_path)
    if not session:
        return {'type': 'none'}
    return _get_next(db_path, session['id'], session['school_ids'])


def record_comparison(db_path: str, session_id: int,
                       a_id: int, b_id: int, winner_id: int) -> dict:
    """Record a comparison result and return the next comparison or completion."""
    session = models.get_active_pairwise_session(db_path)
    if not session or session['id'] != session_id:
        return {'type': 'complete'}
    models.save_pairwise_comparison(db_path, session_id, a_id, b_id, winner_id)
    return _get_next(db_path, session_id, session['school_ids'])


def _get_next(db_path: str, session_id: int, school_ids: list[int]) -> dict:
    comparisons = models.get_pairwise_comparisons(db_path, session_id)
    memo = _build_memo(comparisons)
    all_schools = models.get_all_schools(db_path)
    try:
        ordered = _merge_sort(list(school_ids), memo)
        _apply_pairwise_ranks(db_path, ordered, all_schools, session_id)
        return {'type': 'complete'}
    except _NeedComparison as e:
        school_a = next(s for s in all_schools if s['id'] == e.a_id)
        school_b = next(s for s in all_schools if s['id'] == e.b_id)
        return {
            'type': 'comparison',
            'session_id': session_id,
            'school_a': school_a,
            'school_b': school_b,
            'comparisons_done': len(comparisons),
        }
