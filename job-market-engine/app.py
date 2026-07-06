import os
import json
from flask import Flask, redirect, url_for, render_template, request, jsonify
import database, models, ranking

_HERE = os.path.dirname(os.path.abspath(__file__))

def create_app(db_path: str = None) -> Flask:
    if db_path is None:
        config = json.load(open(os.path.join(_HERE, 'config.json')))
        db_path = os.path.expanduser(config['db_path'])
    database.init_db(db_path)

    app = Flask(__name__)
    app.config['DB_PATH'] = db_path

    @app.context_processor
    def inject_globals():
        from datetime import date, timedelta
        triage_counts = models.get_triage_counts(db_path)
        soon = (date.today() + timedelta(days=60)).isoformat()
        return dict(
            posting_count=triage_counts.get('needs_decision') or None,
            last_sync=models.get_last_sync_time(db_path),
            deadline_soon=soon,
            triage_counts=triage_counts,
        )

    @app.route('/')
    def index():
        return redirect(url_for('jobs'))

    @app.route('/ranking')
    def ranking_view():
        schools = models.get_all_schools(db_path)
        weights = models.get_criteria_weights(db_path)
        criteria = {s['id']: models.get_criteria(db_path, s['id']) for s in schools}
        session = models.get_active_pairwise_session(db_path)
        return render_template('ranking.html', schools=schools, weights=weights,
                               criteria=criteria, active_session=session)

    @app.route('/jobs')
    def jobs():
        all_postings = models.get_job_postings(db_path, mode='all')
        groups = {k: [] for k in ('needs_decision', 'applying', 'strategic', 'maybe', 'skip')}
        for p in all_postings:
            groups.setdefault(p.get('triage_decision') or 'needs_decision', []).append(p)
        return render_template('jobs.html', groups=groups, total=len(all_postings))

    @app.route('/cities')
    def cities():
        city_list = models.get_cities(db_path)
        return render_template('cities.html', cities=city_list)

    @app.route('/tracker')
    def tracker():
        postings = models.get_job_postings(db_path, mode='full')
        status_counts = {}
        for p in postings:
            status_counts[p['status']] = status_counts.get(p['status'], 0) + 1
        return render_template('tracker.html', postings=postings,
                               status_counts=status_counts)

    _register_api(app, db_path)
    return app


def _register_api(app: Flask, db_path: str) -> None:
    """All /api/* routes."""

    @app.route('/api/schools')
    def api_schools():
        return jsonify(models.get_all_schools(db_path))

    @app.route('/api/sync', methods=['POST'])
    def api_sync():
        import sync
        results = sync.run_sync(db_path, json.load(open(os.path.join(_HERE, 'config.json'))))
        return jsonify(results)

    @app.route('/api/schools/<int:school_id>/criteria', methods=['POST'])
    def api_update_criteria(school_id):
        data = request.get_json()
        models.update_criteria(db_path, school_id,
            research_prestige=int(data['research_prestige']),
            geo_desirability=int(data['geo_desirability']),
            salary_col=int(data['salary_col']),
            teaching_load=int(data['teaching_load']),
            phd_quality=int(data['phd_quality']))
        return jsonify({'status': 'ok'})

    @app.route('/api/criteria-weights', methods=['GET'])
    def api_get_weights():
        return jsonify(models.get_criteria_weights(db_path))

    @app.route('/api/criteria-weights', methods=['POST'])
    def api_set_weights():
        data = request.get_json()
        total = sum(float(v) for v in data.values())
        if abs(total - 1.0) > 0.01:
            return jsonify({'error': 'weights must sum to 1.0'}), 400
        models.set_criteria_weights(db_path,
            research_prestige=float(data['research_prestige']),
            geo_desirability=float(data['geo_desirability']),
            salary_col=float(data['salary_col']),
            teaching_load=float(data['teaching_load']),
            phd_quality=float(data['phd_quality']))
        ranking.update_all_rankings(db_path)
        return jsonify({'status': 'ok'})

    @app.route('/api/ranking/recalculate', methods=['POST'])
    def api_recalculate():
        ranking.update_all_rankings(db_path)
        return jsonify({'status': 'ok', 'schools': models.get_all_schools(db_path)})

    @app.route('/api/jobs')
    def api_jobs():
        mode = request.args.get('mode', 'soft')
        return jsonify(models.get_job_postings(db_path, mode=mode))

    @app.route('/api/jobs/<int:posting_id>/status', methods=['POST'])
    def api_job_status(posting_id):
        data = request.get_json()
        models.update_posting_status(db_path, posting_id, data['status'])
        return jsonify({'status': 'ok'})

    @app.route('/api/jobs/<int:posting_id>/triage', methods=['POST'])
    def api_job_triage(posting_id):
        data = request.get_json()
        models.update_posting_triage(db_path, posting_id, data['decision'])
        return jsonify({'status': 'ok'})

    @app.route('/api/jobs/<int:posting_id>/notes', methods=['POST'])
    def api_job_notes(posting_id):
        data = request.get_json()
        models.update_posting_notes(db_path, posting_id, data['notes'])
        return jsonify({'status': 'ok'})

    @app.route('/api/cities/<city>/toggle', methods=['POST'])
    def api_city_toggle(city):
        data = request.get_json()
        models.set_city_excluded(db_path, city, data['excluded'])
        return jsonify({'status': 'ok'})

    @app.route('/api/pairwise/start', methods=['POST'])
    def api_pairwise_start():
        return jsonify(ranking.start_pairwise_session(db_path))

    @app.route('/api/pairwise/resume', methods=['GET'])
    def api_pairwise_resume():
        return jsonify(ranking.resume_pairwise_session(db_path))

    @app.route('/api/pairwise/record', methods=['POST'])
    def api_pairwise_record():
        data = request.get_json()
        result = ranking.record_comparison(db_path,
            session_id=data['session_id'],
            a_id=data['a_id'],
            b_id=data['b_id'],
            winner_id=data['winner_id'])
        return jsonify(result)


if __name__ == '__main__':
    config = json.load(open(os.path.join(_HERE, 'config.json')))
    db_path = os.path.expanduser(config['db_path'])
    flask_app = create_app(db_path)
    flask_app.run(port=config.get('port', 5050), debug=False)
