import json
import unittest
from types import SimpleNamespace

import numpy as np

from do_hieu_nang import PerformanceMeter, describe_performance
from quan_ly_phien import SessionStore


def frame(frame_id, captured_at):
    return SimpleNamespace(frame_id=frame_id, captured_at=captured_at,
                           frame=np.zeros((48, 64, 3), dtype=np.uint8))


class PerformanceTests(unittest.TestCase):
    def test_duplicate_display_and_old_output_are_not_counted(self):
        meter = PerformanceMeter(10)
        packet = frame(1, 10.1)
        meter.display(packet)
        meter.display(packet)
        output = SimpleNamespace(source=packet, processing_ms=20, detections=[])
        meter.output(output, 10.2)
        meter.output(output, 10.3)
        output.source = frame(0, 9.9)
        meter.output(output, 10.4)
        result = meter.snapshot(11)
        self.assertEqual(result['display_unique_fps'], 1)
        self.assertEqual(result['ui_refresh_fps'], 2)
        self.assertEqual(result['ai_output_count'], 1)
        self.assertAlmostEqual(result['capture_to_ui_p95_ms'], 100)
        self.assertEqual(result['assessment'], 'INSUFFICIENT')

    def test_percentiles_are_bounded_but_counts_cover_entire_session(self):
        meter = PerformanceMeter(0, capacity=3)
        for i, value in enumerate([10, 20, 30, 40]):
            packet = frame(i + 1, i + 0.1)
            meter.display(packet)
            meter.output(SimpleNamespace(source=packet, processing_ms=value, detections=[1]),
                         i + 0.7)
        result = meter.snapshot(4)
        self.assertEqual(result['ai_output_count'], 4)
        self.assertEqual(result['percentile_window_count'], 3)
        self.assertEqual(result['processing_p50_ms'], 30)
        self.assertAlmostEqual(result['processing_p95_ms'], 39)
        self.assertEqual(result['stale_output_count'], 4)
        self.assertEqual(result['camera_fps'], 1)
        self.assertEqual(result['resolutions'], ['64x48'])

    def test_targets_use_unique_frames_not_ui_refreshes(self):
        meter = PerformanceMeter(0)
        for i in range(300):
            packet = frame(i + 1, (i + 1) / 30)
            meter.display(packet)
            meter.output(SimpleNamespace(source=packet, processing_ms=40, detections=[1]),
                         packet.captured_at + 0.05)
        result = meter.snapshot(10)
        self.assertEqual(result['assessment'], 'PASS')
        self.assertEqual(result['display_unique_fps'], 30)
        self.assertIn('P95', describe_performance(result))
        self.assertEqual(meter.snapshot(30)['assessment'], 'BELOW_TARGET')

    def test_metrics_saved_with_config_and_error_session(self):
        store = SessionStore(':memory:', ['Happy'])
        try:
            store.start(0, runtime={'opencv': 'test'})
            metrics = PerformanceMeter(store.started).snapshot(store.started + 1)
            result = store.finish(error=True, performance=metrics)
            self.assertEqual(result['status'], 'ERROR')
            config = json.loads(store.db.execute('SELECT config_json FROM sessions').fetchone()[0])
            self.assertEqual(config['performance'], metrics)
            self.assertEqual(config['runtime']['opencv'], 'test')
        finally:
            store.close()


if __name__ == '__main__':
    unittest.main()
