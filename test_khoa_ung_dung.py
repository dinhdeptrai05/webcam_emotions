import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from khoa_ung_dung import SingleInstance, AlreadyRunningError


class InstanceTests(unittest.TestCase):
    def test_second_instance_is_blocked_and_lock_released(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'camera.lock'
            with SingleInstance(path):
                with self.assertRaises(AlreadyRunningError):
                    with SingleInstance(path):
                        self.fail('Second lock acquired')
                script = ('import sys; from khoa_ung_dung import SingleInstance, AlreadyRunningError\n'
                          'try:\n with SingleInstance(sys.argv[1]): sys.exit(2)\n'
                          'except AlreadyRunningError: sys.exit(0)\n')
                result = subprocess.run([sys.executable, '-c', script, str(path)],
                                        capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
            with SingleInstance(path):
                pass

    def test_duplicate_app_is_blocked_before_session_recovery(self):
        import nhan_dien_cam_xuc as app
        real_lock = SingleInstance
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'camera.lock'
            with real_lock(path), patch.object(app, 'SingleInstance', lambda ignored: real_lock(path)), \
                    patch.object(app, 'run_app') as runner, \
                    patch('sys.argv', ['nhan_dien_cam_xuc.py']), patch('builtins.print'):
                app.main()
                runner.assert_not_called()
