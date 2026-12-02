import io
import json
import queue
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from dieu_khien import PREFIX, emit_event, read_commands


class ControlTests(unittest.TestCase):
    def test_commands_and_eof_close_camera(self):
        commands = queue.Queue()
        read_commands(io.StringIO('start\ninvalid\nend\nclose\n'), commands)
        self.assertEqual([commands.get_nowait() for _ in range(4)],
                         [ord('s'), ord('e'), ord('q'), ord('q')])

    def test_events_are_machine_readable(self):
        stream = io.StringIO()
        with patch('sys.stdout', stream):
            emit_event(False, 'ignored')
            emit_event(True, 'started', session_id='test')
        self.assertEqual(json.loads(stream.getvalue()[len(PREFIX):]),
                         {'event': 'started', 'session_id': 'test'})

    def test_main_loop_accepts_commands_and_closes_session(self):
        import nhan_dien_cam_xuc as app
        from quan_ly_phien import SessionStore

        class Frames:
            def read(self):
                return 1, SimpleNamespace(frame_id=1, captured_at=time.monotonic(),
                                          frame=np.zeros((480, 640, 3), dtype=np.uint8))

        class Pipeline:
            error = None
            capture_fps = 30
            frames = Frames()
            outputs = SimpleNamespace(read=lambda after: (0, None))

            def __init__(self, *args):
                pass

            def start(self):
                pass

            def close(self):
                return True

        stream = io.StringIO()
        gui = {key: (lambda *args: None) for key in
               ['namedWindow', 'resizeWindow', 'imshow', 'destroyAllWindows']}
        gui.update(waitKey=lambda *args: -1, getWindowProperty=lambda *args: 1)
        with patch.object(app, 'RealtimePipeline', Pipeline), \
                patch.object(app, 'SessionStore', lambda path, labels, *a, **kw:
                             SessionStore(':memory:', labels, *a, **kw)), \
                patch.multiple(app.cv2, **gui), \
                patch('sys.argv', ['nhan_dien_cam_xuc.py', '--controlled']), \
                patch('sys.stdin', io.StringIO('start\nend\nclose\n')), \
                patch('sys.stdout', stream):
            app.main()
        events = [json.loads(line[len(PREFIX):]) for line in stream.getvalue().splitlines()
                  if line.startswith(PREFIX)]
        events = [event for event in events if event['event'] != 'camera_state']
        self.assertEqual([event['event'] for event in events],
                         ['ready', 'started', 'ended', 'stopped'])
        self.assertEqual(events[2]['status'], 'INSUFFICIENT')
        self.assertFalse(events[-1]['error'])


if __name__ == '__main__':
    unittest.main()
