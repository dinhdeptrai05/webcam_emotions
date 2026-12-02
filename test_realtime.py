import threading
import unittest

from xu_ly_realtime import LatestSlot, RealtimePipeline


class FakeCamera:
    def __init__(self):
        self.allowed = threading.Event()
        self.allowed.set()
        self.released = False
        self.frame = 0

    def isOpened(self):
        return True

    def read(self):
        self.allowed.wait(0.01)
        self.allowed.clear()
        self.frame += 1
        return True, self.frame

    def release(self):
        self.released = True


class RealtimeTests(unittest.TestCase):
    def test_slot_overwrites_and_never_repeats_a_version(self):
        slot = LatestSlot()
        for i in range(100):
            slot.publish(i)
        version, value = slot.read()
        self.assertEqual(value, 99)
        self.assertEqual(slot.read(version), (version, None))

    def test_slow_ai_skips_backlog_and_capture_continues(self):
        camera = FakeCamera()
        entered, unblock, second = threading.Event(), threading.Event(), threading.Event()
        processed = []

        def analyze(frame):
            processed.append(frame)
            if len(processed) == 1:
                entered.set()
                unblock.wait(2)
            else:
                second.set()
            return [frame]

        pipeline = RealtimePipeline(lambda: camera, lambda: analyze)
        pipeline.start()
        try:
            self.assertTrue(entered.wait(2))
            # Chờ frame mới trong lúc AI bị chặn, không dùng camera thật.
            version, _ = pipeline.frames.read()
            for _ in range(4):
                camera.allowed.set()
                new_version, packet = pipeline.frames.read(version, timeout=1)
                self.assertGreater(new_version, version)
                version = new_version
            newest = packet.frame
            unblock.set()
            self.assertTrue(second.wait(2))
            self.assertGreaterEqual(processed[1], newest)
            self.assertIsNone(pipeline.error)
        finally:
            unblock.set()
            self.assertTrue(pipeline.close())
        self.assertTrue(camera.released)

    def test_ai_error_signals_shutdown_and_releases_camera(self):
        camera = FakeCamera()

        def broken_factory():
            raise ValueError('missing model')

        pipeline = RealtimePipeline(lambda: camera, broken_factory)
        pipeline.start()
        self.assertTrue(pipeline.stop_event.wait(2))
        self.assertTrue(pipeline.close())
        self.assertIn('missing model', pipeline.error)
        self.assertTrue(camera.released)

    def test_camera_error_is_reported(self):
        camera = FakeCamera()
        camera.read = lambda: (False, None)
        pipeline = RealtimePipeline(lambda: camera, lambda: lambda frame: [], retry_delay=0.01)
        pipeline.start()
        self.assertTrue(pipeline.stop_event.wait(2))
        self.assertTrue(pipeline.close())
        self.assertIn('Camera:', pipeline.error)
        self.assertTrue(camera.released)

    def test_camera_recovers_and_frame_ids_remain_increasing(self):
        broken = FakeCamera()
        broken.read = lambda: (False, None)
        healthy = FakeCamera()
        calls = []

        def factory():
            calls.append(1)
            return broken if len(calls) == 1 else healthy

        pipeline = RealtimePipeline(factory, lambda: lambda frame: [], retry_delay=0.01)
        pipeline.start()
        try:
            _, packet = pipeline.frames.read(timeout=1)
            self.assertIsNotNone(packet)
            self.assertEqual(pipeline.camera_state, 'ready')
            self.assertEqual(pipeline.reconnect_count, 1)
            self.assertIsNone(pipeline.error)
            self.assertTrue(broken.released)
        finally:
            self.assertTrue(pipeline.close())
        self.assertTrue(healthy.released)

    def test_stop_interrupts_reconnect_wait(self):
        camera = FakeCamera()
        camera.read = lambda: (False, None)
        failed = threading.Event()

        def factory():
            failed.set()
            return camera

        pipeline = RealtimePipeline(factory, lambda: lambda frame: [], retry_delay=30)
        pipeline.start()
        self.assertTrue(failed.wait(1))
        self.assertTrue(pipeline.close(timeout=0.5))
        self.assertTrue(camera.released)

    def test_retries_are_bounded(self):
        calls = []

        def factory():
            calls.append(1)
            raise RuntimeError('unplugged')

        pipeline = RealtimePipeline(factory, lambda: lambda frame: [], retries=3, retry_delay=0.001)
        pipeline.start()
        self.assertTrue(pipeline.stop_event.wait(1))
        self.assertTrue(pipeline.close())
        self.assertEqual(len(calls), 4)
        self.assertEqual(pipeline.camera_state, 'error')


if __name__ == '__main__':
    unittest.main()
