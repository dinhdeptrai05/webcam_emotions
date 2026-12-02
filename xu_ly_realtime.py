"""Hai worker camera/AI với bộ đệm một phần tử, không tích hàng đợi frame."""
import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class FramePacket:
    frame_id: int
    captured_at: float
    frame: object


@dataclass(frozen=True)
class AnalysisPacket:
    source: FramePacket
    detections: object
    processing_ms: float


class LatestSlot:
    def __init__(self):
        self.condition = threading.Condition()
        self.version = 0
        self.value = None

    def publish(self, value):
        with self.condition:
            self.version += 1
            self.value = value
            self.condition.notify_all()

    def read(self, after=0, timeout=0):
        with self.condition:
            if timeout and self.version <= after:
                self.condition.wait_for(lambda: self.version > after, timeout)
            return self.version, self.value if self.version > after else None


class RealtimePipeline:
    def __init__(self, camera_factory, analyzer_factory, retries=3, retry_delay=0.5):
        self.camera_factory = camera_factory
        self.analyzer_factory = analyzer_factory
        self.frames = LatestSlot()
        self.outputs = LatestSlot()
        self.stop_event = threading.Event()
        self.error = None
        self.error_lock = threading.Lock()
        self.capture_fps = 0.0
        self.threads = []
        self.retries = retries
        self.retry_delay = retry_delay
        self.camera_state = 'opening'
        self.reconnect_count = 0
        self.last_capture_progress = time.monotonic()

    def fail(self, message):
        with self.error_lock:
            if self.error is None:
                self.error = message
        self.stop_event.set()

    def start(self):
        for name, target in [('Camera', self.capture), ('AI', self.infer)]:
            thread = threading.Thread(name=name, target=target, daemon=True)
            self.threads.append(thread)
            thread.start()

    def capture(self):
        camera = None
        attempts = 0
        frame_id = 0
        previous = None
        try:
            while not self.stop_event.is_set():
                try:
                    if camera is None:
                        self.last_capture_progress = time.monotonic()
                        camera = self.camera_factory()
                        if not camera.isOpened():
                            raise RuntimeError('Khong mo duoc camera.')
                    ok, frame = camera.read()
                    if not ok or frame is None:
                        raise RuntimeError('Khong doc duoc camera.')
                except Exception as exc:
                    if camera is not None:
                        camera.release()
                        camera = None
                    self.capture_fps = 0.0
                    self.camera_state = 'reconnecting'
                    previous = None
                    if attempts >= self.retries:
                        raise RuntimeError(f'{exc} Da thu ket noi lai {self.retries} lan.') from exc
                    attempts += 1
                    self.reconnect_count += 1
                    if self.stop_event.wait(self.retry_delay):
                        break
                    continue
                now = time.monotonic()
                self.capture_fps = 1 / max(now - previous, 1e-6) if previous else 0.0
                previous = now
                attempts = 0
                self.camera_state = 'ready'
                self.last_capture_progress = now
                frame_id += 1
                self.frames.publish(FramePacket(frame_id, now, frame))
        except Exception as exc:
            self.camera_state = 'error'
            self.fail(f'Camera: {exc}')
        finally:
            if camera is not None:
                camera.release()
            if self.camera_state != 'error':
                self.camera_state = 'stopped'

    def infer(self):
        try:
            analyze = self.analyzer_factory()
            version = 0
            while not self.stop_event.is_set():
                version, packet = self.frames.read(version, timeout=0.1)
                if packet is None:
                    continue
                started = time.monotonic()
                detections = analyze(packet.frame)
                if not self.stop_event.is_set():
                    self.outputs.publish(AnalysisPacket(
                        packet, detections, (time.monotonic() - started) * 1000))
        except Exception as exc:
            self.fail(f'AI: {exc}')

    def close(self, timeout=2.0):
        self.stop_event.set()
        deadline = time.monotonic() + timeout
        for thread in self.threads:
            thread.join(max(0, deadline - time.monotonic()))
        return not any(thread.is_alive() for thread in self.threads)
