"""Ghép mặt bằng IoU và làm mượt xác suất theo thời gian, không nhận dạng người."""
import math

import numpy as np


def overlap(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2 = min(a[0] + a[2], b[0] + b[2])
    y2 = min(a[1] + a[3], b[1] + b[3])
    intersection = max(0, x2 - x1) * max(0, y2 - y1)
    union = a[2] * a[3] + b[2] * b[3] - intersection
    return float(intersection / union) if union > 0 else 0.0


class FaceTracker:
    def __init__(self, smoothing=0.4, timeout=0.8, min_iou=0.3):
        self.smoothing = smoothing
        self.timeout = timeout
        self.min_iou = min_iou
        self.reset()

    def reset(self):
        self.tracks = {}
        self.next_id = 1
        self.primary_id = None

    def set_smoothing(self, smoothing):
        self.smoothing = smoothing
        for track in self.tracks.values():
            track['probabilities'] = None

    def update(self, detections, now):
        """Nhận (face, vector xác suất), trả kết quả của các mặt đang thấy."""
        self.tracks = {key: track for key, track in self.tracks.items()
                       if now - track['seen'] <= self.timeout}
        candidates = []
        for i, (face, _) in enumerate(detections):
            for key, track in self.tracks.items():
                score = overlap(face[:4], track['box'])
                if score >= self.min_iou:
                    candidates.append((score, i, key))
        assigned = {}
        used = set()
        for _, i, key in sorted(candidates, reverse=True):
            if i not in assigned and key not in used:
                assigned[i] = key
                used.add(key)
        results = []
        for i, (face, probabilities) in enumerate(detections):
            key = assigned.get(i)
            if key is None:
                key = self.next_id
                self.next_id += 1
                smooth = probabilities.copy()
            else:
                previous = self.tracks[key]
                elapsed = now - previous['seen']
                # Không giữ cảm xúc cũ qua khoảng mất mặt dài.
                alpha = (1.0 if elapsed > 0.3 or self.smoothing == 0
                         else 1 - math.exp(-max(elapsed, 0) / self.smoothing))
                smooth = (probabilities.copy() if previous['probabilities'] is None else
                          (1 - alpha) * previous['probabilities'] + alpha * probabilities)
            self.tracks[key] = {'box': face[:4].copy(), 'seen': now,
                                'probabilities': smooth}
            index = int(np.argmax(smooth))
            results.append((face, key, index, float(smooth[index]),
                            float(np.max(probabilities))))
        if self.primary_id is None and results:
            self.primary_id = max(results, key=lambda item: item[0][2] * item[0][3])[1]
        # Giữ ID chính đến cuối phiên; không chuyển sang người khác khi mất mặt.
        return results
