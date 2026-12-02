import unittest

import numpy as np

from quan_ly_phien import SessionStore
from theo_doi_cam_xuc import FaceTracker


def detection(x, label=0):
    scores = np.zeros(7, dtype=np.float32)
    scores[label] = 1
    return np.array([x, 0, 100, 100], dtype=np.float32), scores


class TrackingTests(unittest.TestCase):
    def test_ids_follow_positions_not_detection_order(self):
        tracker = FaceTracker()
        first = tracker.update([detection(0), detection(300)], 0)
        second = tracker.update([detection(305), detection(5)], 0.1)
        self.assertEqual([row[1] for row in second],
                         [first[1][1], first[0][1]])
        self.assertEqual(len({row[1] for row in second}), 2)

    def test_one_noisy_frame_then_sustained_emotion(self):
        tracker = FaceTracker()
        tracker.update([detection(0, 0)], 0)
        noisy = tracker.update([detection(0, 1)], 0.03)
        self.assertEqual(noisy[0][2], 0)
        for i in range(2, 31):
            stable = tracker.update([detection(0, 1)], i * 0.03)
        self.assertEqual(stable[0][2], 1)

    def test_expired_primary_is_not_replaced(self):
        tracker = FaceTracker()
        primary = tracker.update([detection(0)], 0)[0][1]
        self.assertEqual(tracker.update([], 0.2), [])
        new_id = tracker.update([detection(0)], 1)[0][1]
        self.assertNotEqual(primary, new_id)
        self.assertEqual(tracker.primary_id, primary)
        tracker.reset()
        self.assertIsNone(tracker.primary_id)

    def test_disable_smoothing_and_gap_reset(self):
        for smoothing, delta in ((0, 0.03), (0.4, 0.4)):
            tracker = FaceTracker(smoothing=smoothing)
            tracker.update([detection(0, 0)], 0)
            self.assertEqual(tracker.update([detection(0, 1)], delta)[0][2], 1)

    def test_face_id_saved_and_low_confidence_excluded(self):
        store = SessionStore(':memory:', ['Happy', 'Sad'])
        try:
            store.start(0)
            store.sample('Happy', 0.9, face_id=3)
            store.last_sample -= 1
            store.sample('Sad', 0.1, face_id=3)
            self.assertEqual(store.summary()['count'], 1)
            self.assertEqual(store.db.execute('SELECT face_id FROM records').fetchone()[0], '3')
        finally:
            store.close()


if __name__ == '__main__':
    unittest.main()
