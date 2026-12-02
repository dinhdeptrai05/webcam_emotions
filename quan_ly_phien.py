"""Lưu phiên và thống kê cảm xúc cục bộ bằng SQLite, không lưu hình ảnh."""
import json
import sqlite3
import time
import uuid
from datetime import datetime, timezone


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class SessionStore:
    def __init__(self, path, labels, threshold=0.5, interval=0.5, min_samples=5,
                 recover=True):
        self.labels = tuple(labels)
        self.threshold = threshold
        self.interval = interval
        self.min_samples = min_samples
        self.session_id = None
        self.started = None
        self.last_sample = None
        self.db = sqlite3.connect(path)
        self.db.execute('PRAGMA foreign_keys = ON')
        self.db.executescript('''
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                start_time TEXT NOT NULL,
                end_time TEXT,
                duration_sec REAL,
                status TEXT NOT NULL,
                config_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS records (
                record_id INTEGER PRIMARY KEY,
                session_id TEXT NOT NULL REFERENCES sessions(session_id)
                    ON DELETE CASCADE,
                timestamp TEXT NOT NULL,
                elapsed_sec REAL NOT NULL,
                emotion_label TEXT NOT NULL,
                confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1)
            );
            CREATE INDEX IF NOT EXISTS records_session_time
                ON records(session_id, elapsed_sec);
        ''')
        columns = {row[1] for row in self.db.execute('PRAGMA table_info(records)')}
        if 'face_id' not in columns:
            with self.db:
                self.db.execute('ALTER TABLE records ADD COLUMN face_id TEXT')
        # Những phiên còn ACTIVE từ lần chạy trước đã bị gián đoạn.
        if recover:
            with self.db:
                self.db.execute(
                    "UPDATE sessions SET status='ERROR', end_time=? "
                    "WHERE status='ACTIVE'", (utc_now(),)
                )

    def start(self, camera, smoothing=0.4, runtime=None):
        if self.session_id is not None:
            return
        session_id = str(uuid.uuid4())
        config = json.dumps({
            'camera': camera, 'threshold': self.threshold,
            'sampling_interval': self.interval, 'min_samples': self.min_samples,
            'face_policy': 'locked_primary_track',
            'smoothing_seconds': smoothing, 'tracker': 'IoU',
            'statistics': 'confidence_weighted',
            'runtime': runtime or {},
        })
        with self.db:
            self.db.execute(
                'INSERT INTO sessions(session_id,start_time,status,config_json) '
                "VALUES (?,?,'ACTIVE',?)", (session_id, utc_now(), config)
            )
        self.session_id = session_id
        self.started = time.monotonic()
        self.last_sample = None

    def apply_settings(self, threshold, interval, smoothing):
        if self.session_id is not None:
            with self.db:
                config = json.loads(self.db.execute(
                    'SELECT config_json FROM sessions WHERE session_id=?',
                    (self.session_id,)).fetchone()[0])
                config.setdefault('settings_changes', []).append({
                    'timestamp': utc_now(), 'elapsed_sec': time.monotonic() - self.started,
                    'threshold': threshold, 'sampling_interval': interval,
                    'smoothing_seconds': smoothing,
                })
                self.db.execute('UPDATE sessions SET config_json=? WHERE session_id=?',
                                (json.dumps(config, allow_nan=False), self.session_id))
        self.threshold = threshold
        self.interval = interval
        self.last_sample = None

    def sample(self, label, confidence, face_id=None):
        if self.session_id is None:
            return
        if label not in self.labels or not self.threshold <= confidence <= 1:
            return
        now = time.monotonic()
        if self.last_sample is not None and now - self.last_sample < self.interval:
            return
        with self.db:
            self.db.execute(
                'INSERT INTO records(session_id,timestamp,elapsed_sec,'
                'emotion_label,confidence,face_id) VALUES (?,?,?,?,?,?)',
                (self.session_id, utc_now(), now - self.started, label, confidence,
                 str(face_id) if face_id is not None else None)
            )
        self.last_sample = now

    def summary(self, session_id=None):
        session_id = session_id or self.session_id
        rows = self.db.execute(
            'SELECT emotion_label,COUNT(*),SUM(confidence) FROM records '
            'WHERE session_id=? GROUP BY emotion_label', (session_id,)
        ).fetchall()
        weights = {label: 0.0 for label in self.labels}
        count = 0
        for label, n, weight in rows:
            weights[label] = weight
            count += n
        total = sum(weights.values())
        percentages = {label: weight / total * 100 if total else 0.0
                       for label, weight in weights.items()}
        enough = count >= self.min_samples
        # Chưa có tracking/thời lượng ổn định: không ép chọn khi hòa điểm.
        highest = max(weights.values(), default=0)
        winners = [label for label, weight in weights.items()
                   if highest > 0 and abs(weight - highest) < 1e-9]
        dominant = winners[0] if enough and len(winners) == 1 else None
        return {'count': count, 'percentages': percentages,
                'dominant': dominant, 'enough': enough}

    def finish(self, error=False, performance=None):
        if self.session_id is None:
            return None
        result = self.summary()
        result['session_id'] = self.session_id
        status = 'ERROR' if error else (
            'COMPLETED' if result['enough'] else 'INSUFFICIENT'
        )
        with self.db:
            if performance is not None:
                config = json.loads(self.db.execute(
                    'SELECT config_json FROM sessions WHERE session_id=?',
                    (self.session_id,)).fetchone()[0])
                config['performance'] = performance
                self.db.execute('UPDATE sessions SET config_json=? WHERE session_id=?',
                                (json.dumps(config, allow_nan=False), self.session_id))
            self.db.execute(
                'UPDATE sessions SET end_time=?,duration_sec=?,status=? '
                'WHERE session_id=?',
                (utc_now(), time.monotonic() - self.started, status, self.session_id)
            )
        self.session_id = None
        result['status'] = status
        result['performance'] = performance
        return result

    def history(self):
        return self.db.execute(
            'SELECT session_id,start_time,status,duration_sec FROM sessions '
            'ORDER BY start_time DESC LIMIT 20'
        ).fetchall()

    def close(self):
        try:
            self.finish(error=True)
        finally:
            self.db.close()


def print_summary(result):
    print(f"\nPhien: {result['session_id']} | {result['status']}")
    print(f"So mau hop le: {result['count']}")
    if not result['enough']:
        print('Khong du du lieu de ket luan.')
    else:
        print('Cam xuc chu dao:', result['dominant'] or 'Hoa diem')
    for label, percentage in result['percentages'].items():
        print(f'  {label:10s}: {percentage:5.1f}%')
    if result.get('performance'):
        # Giữ terminal tương thích cả khi Windows chưa bật UTF-8.
        metrics = result['performance']
        print(f"Performance: {metrics['assessment']} | "
              f"Display: {metrics['display_unique_fps']:.1f} FPS | "
              f"AI: {metrics['ai_consumed_fps']:.1f}/s")
