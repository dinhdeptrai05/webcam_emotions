import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cai_dat import DEFAULTS, load_settings, save_settings, validate


class SettingsTests(unittest.TestCase):
    def test_invalid_values(self):
        for key, values in {'camera': [-1, 0.5, True], 'threshold': [-0.1, 1.1, float('nan')],
                            'sample_interval': [0, -1, float('inf')],
                            'smoothing': [-1, 'abc', None]}.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    validate({**DEFAULTS, key: value})

    def test_save_load_and_failed_replace_preserves_old_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'settings.json'
            self.assertEqual(load_settings(path), DEFAULTS)
            self.assertFalse(path.exists())
            settings = {**DEFAULTS, 'camera': 1, 'threshold': 0.7}
            save_settings(settings, path)
            self.assertEqual(load_settings(path), settings)
            with self.assertRaises(ValueError):
                save_settings({**settings, 'sample_interval': 0}, path)
            with patch('cai_dat.os.replace', side_effect=OSError('simulated failure')):
                with self.assertRaises(OSError):
                    save_settings(DEFAULTS, path)
            self.assertEqual(load_settings(path), settings)
            self.assertEqual(len(list(Path(directory).iterdir())), 1)


if __name__ == '__main__':
    unittest.main()
