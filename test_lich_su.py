import sqlite3
import tempfile
import unittest
from pathlib import Path

from lich_su_phien import HistoryRepository, LABELS
from quan_ly_phien import SessionStore


class HistoryTests(unittest.TestCase):
    def test_delete_is_scoped_and_rejects_active(self):
        store = SessionStore(self.path, LABELS)
        try:
            store.start(0)
            store.sample('Happy', 0.9)
            reader = HistoryRepository(self.path)
            with self.assertRaises(ValueError):
                reader.delete_session(store.session_id)
            self.assertEqual(store.summary()['count'], 1)
            first = store.session_id
            store.finish()
            store.start(0)
            store.sample('Sad', 0.9)
            second = store.session_id
            self.assertTrue(reader.delete_session(first))
            self.assertIsNone(reader.detail(first))
            self.assertEqual(len(reader.detail(second)[1]), 1)
            self.assertFalse(reader.delete_session(first))
            self.assertEqual(store.db.execute('SELECT COUNT(*) FROM records WHERE session_id=?',
                                             (first,)).fetchone()[0], 0)
        finally:
            store.close()

    def test_delete_rolls_back_records_if_session_delete_fails(self):
        store = SessionStore(self.path, LABELS)
        try:
            store.start(0)
            store.sample('Happy', 0.9)
            session_id = store.session_id
            store.finish()
            store.db.execute("CREATE TRIGGER block_delete BEFORE DELETE ON sessions "
                             "BEGIN SELECT RAISE(ABORT, 'simulated failure'); END")
            store.db.commit()
            with self.assertRaises(sqlite3.IntegrityError):
                HistoryRepository(self.path).delete_session(session_id)
            self.assertEqual(len(HistoryRepository(self.path).detail(session_id)[1]), 1)
        finally:
            store.close()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'history.sqlite3'

    def tearDown(self):
        self.temp.cleanup()

    def test_missing_database_is_empty_without_creating_file(self):
        self.assertEqual(HistoryRepository(self.path).sessions(), [])
        self.assertFalse(self.path.exists())

    def test_statistics_match_store_and_reader_does_not_finish_active(self):
        store = SessionStore(self.path, LABELS, min_samples=2)
        try:
            store.start(0)
            store.sample('Happy', 0.9, 1)
            store.last_sample -= 1
            store.sample('Sad', 0.6, 1)
            expected = store.summary()
            reader = HistoryRepository(self.path)
            session, records, config, percentages, dominant = reader.detail(store.session_id)
            self.assertEqual(session['status'], 'ACTIVE')
            self.assertEqual(len(reader.sessions('ACTIVE')), 1)
            self.assertEqual(len(records), 2)
            self.assertEqual(percentages, expected['percentages'])
            self.assertEqual(dominant, expected['dominant'])
            self.assertEqual(config['min_samples'], 2)
            connection = reader.connect()
            try:
                with self.assertRaises(sqlite3.OperationalError):
                    connection.execute('DELETE FROM records')
            finally:
                connection.close()
        finally:
            store.close()

    def test_local_day_filter_and_empty_session(self):
        store = SessionStore(self.path, LABELS)
        try:
            store.start(0)
            session_id = store.session_id
            store.finish()
            with store.db:
                store.db.execute('UPDATE sessions SET start_time=?', ('2026-11-26T18:00:00+00:00',))
            reader = HistoryRepository(self.path)
            self.assertEqual(len(reader.sessions(date='2026-11-27')), 1)
            self.assertEqual(reader.sessions(date='2026-11-26'), [])
            self.assertEqual(reader.sessions('COMPLETED'), [])
            result = reader.detail(session_id)
            self.assertEqual(result[-1], 'Không đủ dữ liệu')
            self.assertEqual(sum(result[-2].values()), 0)
            self.assertIsNone(reader.detail('missing'))
            with self.assertRaises(ValueError):
                reader.sessions(date='2026-99-01')
        finally:
            store.close()

    def test_legacy_records_without_face_id(self):
        store = SessionStore(self.path, LABELS)
        store.start(0)
        session_id = store.session_id
        store.sample('Happy', 0.9)
        store.finish()
        store.close()
        connection = sqlite3.connect(self.path)
        try:
            connection.execute('ALTER TABLE records DROP COLUMN face_id')
            connection.commit()
        finally:
            connection.close()
        records = HistoryRepository(self.path).detail(session_id)[1]
        self.assertIsNone(records[0].get('face_id'))


if __name__ == '__main__':
    unittest.main()
