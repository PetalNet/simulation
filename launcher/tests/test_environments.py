import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mrrsim import cli
from mrrsim.runtime import environments as env


class Previews(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.enterContext(mock.patch.dict(os.environ, LOCALAPPDATA=self.temp.name))
        self.preview = env.Preview("v1", "player.exe", 4, hashlib.sha256(b"game").hexdigest())

    def download(self, payload, exitcode=0):
        # A child process supplies real binary stdout and an independent exit status.
        child = subprocess.Popen(
            [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({payload!r}); sys.exit({exitcode})"],
            stdout=subprocess.PIPE,
        )
        with mock.patch.object(subprocess, "Popen", return_value=child):
            return env.executable(self.preview)

    def test_download_reused_offline_and_corruption_repaired(self):
        path = self.download(b"game")
        with mock.patch.dict(os.environ, PATH=""):
            self.assertEqual(env.executable(self.preview), path)
        path.write_bytes(b"xxxx")
        self.assertEqual(self.download(b"game").read_bytes(), b"game")

    def test_bad_download_never_becomes_a_cached_executable(self):
        for payload, status in [(b"gam", 0), (b"evil", 0), (b"game!", 0), (b"game", 1)]:
            with self.subTest(payload=payload, status=status), self.assertRaises(ValueError):
                self.download(payload, status)
            self.assertFalse(any(p.is_file() for p in Path(self.temp.name).rglob("*")))

    def test_preview_uses_saved_selection_or_one_time_override(self):
        with mock.patch.dict(env.PREVIEWS, other=self.preview), mock.patch.object(env, "launch") as launch:
            self.assertEqual(cli.main(["env", "use", "other"]), 0)
            self.assertEqual(cli.main(["preview", "field"]), 0)
            launch.assert_called_with("field")
            self.assertEqual(cli.main(["preview"]), 0)
            launch.assert_called_with("other")
