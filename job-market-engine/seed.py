import json
import os
import database

SCHOOLS_FILE = os.path.join(os.path.dirname(__file__), 'seed', 'schools.json')

def run(db_path: str) -> None:
    database.init_db(db_path)
    conn = database.get_conn(db_path)
    with open(SCHOOLS_FILE, encoding='utf-8') as f:
        schools = json.load(f)
    for s in schools:
        conn.execute("""
            INSERT OR IGNORE INTO schools (name, city, state, tier, region, carnegie_class, eligible)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (s['name'], s['city'], s['state'], s['tier'], s['region'],
              s.get('carnegie_class'), s.get('eligible', 1)))
    # Insert blank criteria rows for any school that doesn't have one yet
    conn.execute("""
        INSERT OR IGNORE INTO school_criteria (school_id)
        SELECT id FROM schools
        WHERE id NOT IN (SELECT school_id FROM school_criteria)
    """)
    conn.commit()
    conn.close()

if __name__ == '__main__':
    import json as _json
    with open('config.json', encoding='utf-8') as f:
        config = _json.load(f)
    db_path = os.path.expanduser(config['db_path'])
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    run(db_path)
    print(f"Seeded database at {db_path}")
