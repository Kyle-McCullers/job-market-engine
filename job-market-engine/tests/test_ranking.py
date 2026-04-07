import pytest
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import database
import models
import ranking
import seed as seed_module


# ── Helpers ───────────────────────────────────────────────────────────────────

def insert_school(db_path, name, city="Ann Arbor", state="MI", tier="T1",
                  region="Midwest"):
    conn = database.get_conn(db_path)
    cur = conn.execute(
        "INSERT INTO schools (name, city, state, tier, region) VALUES (?,?,?,?,?)",
        (name, city, state, tier, region)
    )
    school_id = cur.lastrowid
    conn.commit()
    conn.close()
    return school_id



# ── Unit tests for calculate_composite_score ─────────────────────────────────

def test_calculate_composite_score_basic():
    criteria = {
        'research_prestige': 5,
        'geo_desirability': 5,
        'salary_col': 5,
        'teaching_load': 5,
        'phd_quality': 5,
    }
    weights = {
        'research_prestige': 0.2,
        'geo_desirability': 0.2,
        'salary_col': 0.2,
        'teaching_load': 0.2,
        'phd_quality': 0.2,
    }
    result = ranking.calculate_composite_score(criteria, weights)
    assert result == pytest.approx(5.0)


def test_calculate_composite_score_none_values():
    criteria = {
        'research_prestige': None,
        'geo_desirability': None,
        'salary_col': None,
        'teaching_load': None,
        'phd_quality': None,
    }
    weights = {
        'research_prestige': 0.40,
        'geo_desirability': 0.25,
        'salary_col': 0.15,
        'teaching_load': 0.10,
        'phd_quality': 0.10,
    }
    result = ranking.calculate_composite_score(criteria, weights)
    assert result == pytest.approx(0.0)


def test_calculate_composite_score_mixed_values():
    criteria = {
        'research_prestige': 10,
        'geo_desirability': None,
        'salary_col': 8,
        'teaching_load': None,
        'phd_quality': 6,
    }
    weights = {
        'research_prestige': 0.40,
        'geo_desirability': 0.25,
        'salary_col': 0.15,
        'teaching_load': 0.10,
        'phd_quality': 0.10,
    }
    # 10*0.40 + 0*0.25 + 8*0.15 + 0*0.10 + 6*0.10 = 4.0 + 0 + 1.2 + 0 + 0.6 = 5.8
    result = ranking.calculate_composite_score(criteria, weights)
    assert result == pytest.approx(5.8)


# ── Integration tests for update_all_rankings ─────────────────────────────────

def test_update_all_rankings_assigns_ranks(db):
    # School A: high scores, School B: low scores
    id_a = insert_school(db, "School A")
    id_b = insert_school(db, "School B")
    models.update_criteria(db, id_a, research_prestige=9, geo_desirability=8,
                           salary_col=8, teaching_load=7, phd_quality=8)
    models.update_criteria(db, id_b, research_prestige=3, geo_desirability=3,
                           salary_col=3, teaching_load=3, phd_quality=3)

    ranking.update_all_rankings(db)

    schools = {s['name']: s for s in models.get_all_schools(db)}
    assert schools['School A']['rank'] == 1
    assert schools['School B']['rank'] == 2
    assert schools['School A']['composite_score'] > schools['School B']['composite_score']


def test_update_all_rankings_tie_breaking(db):
    # Two schools with identical criteria scores — lower id gets rank 1
    id_a = insert_school(db, "Alpha School")
    id_b = insert_school(db, "Beta School")
    # Both get same scores
    for sid in (id_a, id_b):
        models.update_criteria(db, sid, research_prestige=5, geo_desirability=5,
                               salary_col=5, teaching_load=5, phd_quality=5)

    ranking.update_all_rankings(db)

    schools = {s['id']: s for s in models.get_all_schools(db)}
    # Lower school_id should get rank 1
    lower_id = min(id_a, id_b)
    higher_id = max(id_a, id_b)
    assert schools[lower_id]['rank'] == 1
    assert schools[higher_id]['rank'] == 2


def test_update_all_rankings_null_criteria(db):
    # School with real scores vs school with no criteria entered
    id_real = insert_school(db, "Real School")
    id_null = insert_school(db, "Null School")
    models.update_criteria(db, id_real, research_prestige=5, geo_desirability=5,
                           salary_col=5, teaching_load=5, phd_quality=5)
    # id_null has no row in school_criteria at all

    ranking.update_all_rankings(db)

    schools = {s['name']: s for s in models.get_all_schools(db)}
    assert schools['Real School']['rank'] == 1
    assert schools['Null School']['composite_score'] == pytest.approx(0.0)
    assert schools['Null School']['rank'] == 2


def test_update_all_rankings_null_criteria_row_explicit_nulls(db):
    # School has a criteria row but all values are NULL
    id_real = insert_school(db, "Real School")
    id_null = insert_school(db, "Null School")
    models.update_criteria(db, id_real, research_prestige=7, geo_desirability=7,
                           salary_col=7, teaching_load=7, phd_quality=7)
    models.update_criteria(db, id_null, research_prestige=None, geo_desirability=None,
                           salary_col=None, teaching_load=None, phd_quality=None)

    ranking.update_all_rankings(db)

    schools = {s['name']: s for s in models.get_all_schools(db)}
    assert schools['Null School']['composite_score'] == pytest.approx(0.0)
    assert schools['Real School']['rank'] == 1
    assert schools['Null School']['rank'] == 2


def test_update_all_rankings_composite_score_formula(db):
    sid = insert_school(db, "Formula School")
    models.set_criteria_weights(db,
        research_prestige=0.40, geo_desirability=0.25,
        salary_col=0.15, teaching_load=0.10, phd_quality=0.10)
    # Use known values to verify formula correctness with weights (0.40/0.25/0.15/0.10/0.10)
    models.update_criteria(db, sid, research_prestige=10, geo_desirability=8,
                           salary_col=6, teaching_load=4, phd_quality=2)
    # Expected: 10*0.40 + 8*0.25 + 6*0.15 + 4*0.10 + 2*0.10
    #         = 4.0 + 2.0 + 0.9 + 0.4 + 0.2 = 7.5

    ranking.update_all_rankings(db)

    schools = models.get_all_schools(db)
    assert len(schools) == 1
    assert schools[0]['composite_score'] == pytest.approx(7.5)
    assert schools[0]['rank'] == 1


# ── Pairwise engine tests ─────────────────────────────────────────────────────

def test_pairwise_session_start_returns_first_comparison(db):
    seed_module.run(db)
    ranking.update_all_rankings(db)
    result = ranking.start_pairwise_session(db)
    assert result['type'] == 'comparison'
    assert 'school_a' in result
    assert 'school_b' in result

def test_pairwise_record_advances_session(db):
    seed_module.run(db)
    ranking.update_all_rankings(db)
    result = ranking.start_pairwise_session(db)
    session = models.get_active_pairwise_session(db)
    first_pair = (result['school_a']['id'], result['school_b']['id'])
    result2 = ranking.record_comparison(db, session['id'],
                                        result['school_a']['id'],
                                        result['school_b']['id'],
                                        winner_id=result['school_a']['id'])
    assert result2['type'] in ('comparison', 'complete')
    if result2['type'] == 'comparison':
        assert result2['comparisons_done'] >= 1
        second_pair = (result2['school_a']['id'], result2['school_b']['id'])
        assert second_pair != first_pair

def test_pairwise_session_completes_and_applies_ranks(db):
    seed_module.run(db)
    ranking.update_all_rankings(db)
    result = ranking.start_pairwise_session(db)
    session = models.get_active_pairwise_session(db)
    # Drive the session to completion: always pick school_a as winner
    for _ in range(200):  # upper bound — merge sort of 20 needs < 100 comparisons
        if result['type'] == 'complete':
            break
        result = ranking.record_comparison(db, session['id'],
                                           result['school_a']['id'],
                                           result['school_b']['id'],
                                           winner_id=result['school_a']['id'])
    assert result['type'] == 'complete'
    # Top 20 schools must have ranks 1-20 set
    schools = models.get_all_schools(db)
    top20 = sorted([s for s in schools if s['rank'] and s['rank'] <= 20],
                   key=lambda x: x['rank'])
    assert len(top20) == 20
    all_ranks = [s['rank'] for s in schools if s['rank'] is not None]
    assert len(all_ranks) == 60
    assert max(all_ranks) == 60
