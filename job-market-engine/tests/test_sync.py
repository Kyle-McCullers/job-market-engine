import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from unittest.mock import patch
import seed as seed_module
import sync

def test_sync_returns_counts(db):
    seed_module.run(db)
    config = {
        'google_sheet_csv_url': 'https://fake.com/sheet.csv',
        'google_sheet_url': 'https://fake.com/sheet',
        'school_websites': {},
        'aom_username': 'u',
        'aom_password': 'p',
    }
    with patch('ingest.google_sheet.run', return_value={'inserted': 2, 'skipped_unknown': 1, 'skipped_dup': 0}), \
         patch('ingest.school_websites.run', return_value={'inserted': 1, 'errors': 0}), \
         patch('ingest.aom.run', return_value={'inserted': 0, 'skipped_unknown': 0, 'skipped_dup': 0}), \
         patch('sync._notify') as mock_notify:
        result = sync.run_sync(db, config)
    assert result['google_sheet']['inserted'] == 2
    assert result['school_websites']['inserted'] == 1
    mock_notify.assert_called_once()
    notification_msg = mock_notify.call_args[0][0]
    assert '3 new' in notification_msg
