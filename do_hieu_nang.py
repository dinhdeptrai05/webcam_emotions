"""Đo hiệu năng theo phiên bằng monotonic clock; không lưu ảnh."""
from collections import deque

import numpy as np


class PerformanceMeter:
    def __init__(self, started, capacity=3600):
        self.started = started
        self.processing = deque(maxlen=capacity)
        self.latency = deque(maxlen=capacity)
        self.output_count = 0
        self.display_count = 0
        self.ui_count = 0
        self.last_display_id = None
        self.last_output_id = None
        self.first_capture = None
        self.last_capture = None
        self.max_faces = 0
        self.stale_count = 0
        self.resolutions = set()

    def display(self, packet):
        self.ui_count += 1
        if packet is None or packet.captured_at < self.started:
            return
        if packet.frame_id != self.last_display_id:
            self.display_count += 1
            self.last_display_id = packet.frame_id
            self.first_capture = self.first_capture or (packet.frame_id, packet.captured_at)
            self.last_capture = (packet.frame_id, packet.captured_at)
            self.resolutions.add(f'{packet.frame.shape[1]}x{packet.frame.shape[0]}')

    def output(self, packet, received_at):
        if packet.source.captured_at < self.started or packet.source.frame_id == self.last_output_id:
            return
        self.last_output_id = packet.source.frame_id
        self.output_count += 1
        latency = max(0, received_at - packet.source.captured_at) * 1000
        self.processing.append(packet.processing_ms)
        self.latency.append(latency)
        self.stale_count += latency > 500
        self.max_faces = max(self.max_faces, len(packet.detections))

    def snapshot(self, ended):
        duration = max(0, ended - self.started)
        rate = lambda count: count / duration if duration else 0.0
        camera_fps = None
        if self.first_capture and self.last_capture[1] > self.first_capture[1]:
            camera_fps = ((self.last_capture[0] - self.first_capture[0]) /
                          (self.last_capture[1] - self.first_capture[1]))
        percentile = lambda values, p: float(np.percentile(values, p)) if values else None
        p95 = percentile(self.processing, 95)
        enough = duration >= 10 and self.output_count >= 30
        checks = {
            'display_fps_ge_20': rate(self.display_count) >= 20,
            'ai_fps_ge_10': rate(self.output_count) >= 10,
            'processing_p95_le_150ms': p95 is not None and p95 <= 150,
        }
        return {
            'duration_sec': duration, 'ui_refresh_fps': rate(self.ui_count),
            'display_unique_fps': rate(self.display_count), 'camera_fps': camera_fps,
            'ai_consumed_fps': rate(self.output_count), 'ai_output_count': self.output_count,
            'processing_p50_ms': percentile(self.processing, 50), 'processing_p95_ms': p95,
            'capture_to_ui_p50_ms': percentile(self.latency, 50),
            'capture_to_ui_p95_ms': percentile(self.latency, 95),
            'percentile_window_count': len(self.processing), 'percentile_window_limit': self.processing.maxlen,
            'stale_output_count': self.stale_count, 'max_detected_faces': self.max_faces,
            'resolutions': sorted(self.resolutions),
            'assessment': ('INSUFFICIENT' if not enough else 'PASS' if all(checks.values()) else 'BELOW_TARGET'),
            'checks': checks if enough else {},
        }


def describe_performance(metrics):
    if not metrics:
        return 'Phiên này chưa có số đo hiệu năng (phiên cũ hoặc chưa kết thúc).'
    labels = {
        'duration_sec': ('Thời lượng đo', 's'),
        'ui_refresh_fps': ('Nhịp làm mới giao diện', 'FPS'),
        'display_unique_fps': ('Khung hình camera khác nhau đã hiển thị', 'FPS'),
        'camera_fps': ('Tốc độ camera ước tính từ frame ID', 'FPS'),
        'ai_consumed_fps': ('Kết quả AI giao diện nhận được', 'lần/s'),
        'processing_p50_ms': ('Xử lý AI P50', 'ms'),
        'processing_p95_ms': ('Xử lý AI P95', 'ms'),
        'capture_to_ui_p50_ms': ('Từ nhận frame đến UI nhận kết quả P50', 'ms'),
        'capture_to_ui_p95_ms': ('Từ nhận frame đến UI nhận kết quả P95', 'ms'),
    }
    states = {'PASS': 'Đạt các ngưỡng hiệu năng tham chiếu',
              'BELOW_TARGET': 'Có chỉ số chưa đạt ngưỡng tham chiếu',
              'INSUFFICIENT': 'Chưa đủ thời lượng/số kết quả để đánh giá'}
    lines = [states.get(metrics['assessment'], metrics['assessment']), '']
    for key, (title, unit) in labels.items():
        value = metrics.get(key)
        lines.append(f'{title}: {value:.2f} {unit}' if value is not None else f'{title}: chưa có dữ liệu')
    lines.extend([
        '', f"Số kết quả AI: {metrics['ai_output_count']}",
        f"Số mặt lớn nhất trong các kết quả đo: {metrics['max_detected_faces']}",
        f"Kết quả cũ quá 500 ms: {metrics['stale_output_count']}",
        f"Độ phân giải: {', '.join(metrics['resolutions']) or 'chưa có'}",
        f"P50/P95 tính trên {metrics['percentile_window_count']} kết quả gần nhất "
        f"(tối đa {metrics['percentile_window_limit']}).",
        '', 'Ngưỡng tham chiếu: hiển thị ≥20 FPS; AI ≥10 lần/s; xử lý AI P95 ≤150 ms.',
        'Chỉ đánh giá khi phiên ≥10 giây và có ≥30 kết quả AI. Nên đo 30–60 giây.',
        'Không phải đánh giá độ chính xác cảm xúc. Cần có mặt thật trong khung hình',
        'để phép đo bao gồm chi phí mô hình cảm xúc. Không tính độ trễ bên trong camera/driver.',
    ])
    return '\n'.join(lines)
