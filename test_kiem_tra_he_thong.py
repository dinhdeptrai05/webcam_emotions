import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from kiem_tra_he_thong import check_database, run_checks
from quan_ly_phien import SessionStore


class ReadinessTests(unittest.TestCase):
    def test_missing_database_is_not_created(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'missing.sqlite3'
            self.assertEqual(check_database(path)[0], 'PASS')
            self.assertFalse(path.exists())

    def test_active_session_is_warned_not_recovered(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'history.sqlite3'
            store = SessionStore(path, ['Happy'])
            try:
                store.start(0)
                before = hashlib.sha256(path.read_bytes()).hexdigest()
                self.assertEqual(check_database(path)[0], 'WARN')
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
                self.assertEqual(store.db.execute('SELECT status FROM sessions').fetchone()[0], 'ACTIVE')
            finally:
                store.close()

    def test_missing_tables_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'empty.sqlite3'
            connection = sqlite3.connect(path)
            connection.close()
            self.assertEqual(check_database(path)[0], 'FAIL')

    def test_missing_models_block_readiness(self):
        with tempfile.TemporaryDirectory() as directory:
            report = run_checks(Path(directory))
            self.assertFalse(report['ready'])
            models = [check for check in report['checks'] if check['name'].endswith('.onnx')]
            self.assertEqual(len(models), 2)
            self.assertTrue(all(check['status'] == 'FAIL' for check in models))


if __name__ == '__main__':
    unittest.main()
