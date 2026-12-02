import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from cai_dat import DEFAULTS, SettingsWatcher, save_settings
from quan_ly_phien import SessionStore
from theo_doi_cam_xuc import FaceTracker


class LiveSettingsTests(unittest.TestCase):
    def test_watcher_overrides_validation_and_acknowledgement(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            watcher = SettingsWatcher(DEFAULTS, {'camera': 0}, path)
            self.assertIsNone(watcher.poll(0))
            save_settings({**DEFAULTS, 'camera': 2, 'threshold': 0.8}, path)
            changed = watcher.poll(1)
            self.assertEqual(changed['camera'], 0)
            self.assertEqual(changed['threshold'], 0.8)
            watcher.applied_successfully(changed)
            self.assertIsNone(watcher.poll(2))
            # Tạo file JSON hợp lệ nhưng giá trị ngoài miền bằng helper có kiểm soát.
            with patch('cai_dat.validate', side_effect=lambda values: values):
                save_settings({**DEFAULTS, 'threshold': -1}, path)
            with self.assertRaises(ValueError):
                watcher.poll(3)
            self.assertEqual(watcher.applied['threshold'], 0.8)
            self.assertIsNone(watcher.poll(4))

    def test_session_keeps_initial_config_and_change_history(self):
        store = SessionStore(':memory:', ['Happy'])
        try:
            store.start(0)
            store.apply_settings(0.9, 1.0, 0.7)
            store.sample('Happy', 0.8)
            self.assertEqual(store.summary()['count'], 0)
            store.sample('Happy', 0.95)
            self.assertEqual(store.summary()['count'], 1)
            config = json.loads(store.db.execute('SELECT config_json FROM sessions').fetchone()[0])
            self.assertEqual(config['threshold'], 0.5)
            self.assertEqual(config['settings_changes'][0]['threshold'], 0.9)
            self.assertEqual(store.interval, 1.0)
        finally:
            store.close()

    def test_smoothing_update_keeps_track_id_but_resets_probabilities(self):
        tracker = FaceTracker()
        face = np.array([0, 0, 100, 100], dtype=float)
        tracker.update([(face, np.array([1., 0.]))], 0)
        primary = tracker.primary_id
        tracker.set_smoothing(0.6)
        result = tracker.update([(face, np.array([0., 1.]))], 0.1)
        self.assertEqual(result[0][1], primary)
        self.assertEqual(result[0][2], 1)

    def test_switch_camera_closes_old_session_and_opens_new_pipeline(self):
        import nhan_dien_cam_xuc as app
        pipelines = []
        configs = []

        class Pipeline:
            error = None
            capture_fps = 30
            outputs = SimpleNamespace(read=lambda after: (0, None))
            frames = SimpleNamespace(read=lambda: (1, SimpleNamespace(
                frame_id=1, captured_at=time.monotonic(), frame=np.zeros((480, 640, 3), dtype=np.uint8))))

            def __init__(self, *args):
                self.closed = False
                pipelines.append(self)

            def start(self):
                pass

            def close(self):
                self.closed = True
                return True

        class Watcher:
            def __init__(self, *args):
                self.count = 0

            def poll(self):
                self.count += 1
                return {**DEFAULTS, 'camera': 1} if self.count == 2 else None

            def applied_successfully(self, settings):
                pass

        class Store(SessionStore):
            def close(self):
                configs.extend(self.db.execute('SELECT status,config_json FROM sessions').fetchall())
                super().close()

        stream = io.StringIO()
        gui = {key: lambda *args: None for key in
               ['namedWindow', 'resizeWindow', 'imshow', 'destroyAllWindows']}
        gui.update(waitKey=lambda *args: -1, getWindowProperty=lambda *args: 1)
        with patch.object(app, 'RealtimePipeline', Pipeline), \
                patch.object(app, 'SettingsWatcher', Watcher), \
                patch.object(app, 'SessionStore', lambda path, labels, *a, **kw: Store(':memory:', labels, *a, **kw)), \
                patch.object(app, 'load_settings', return_value=DEFAULTS.copy()), \
                patch.multiple(app.cv2, **gui), \
                patch('sys.argv', ['app', '--controlled']), \
                patch('sys.stdin', io.StringIO('start\nclose\n')), patch('sys.stdout', stream):
            app.run_app()
        self.assertEqual(len(pipelines), 2)
        self.assertTrue(all(pipeline.closed for pipeline in pipelines))
        self.assertEqual(len(configs), 1)
        self.assertEqual(configs[0][0], 'INSUFFICIENT')
        self.assertEqual(json.loads(configs[0][1])['camera'], 0)
        self.assertIn('settings_applied', stream.getvalue())


if __name__ == '__main__':
    unittest.main()
