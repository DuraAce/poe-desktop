"""Run the actual launcher against a private journal, from another working directory."""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from ledger import Coins, Ledger, Rates


class CommandTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cwd = Path(folder.name)
        self.project = self.cwd / "project"
        self.project.mkdir()
        root = Path(__file__).resolve().parents[1]
        for source in root.glob("*.py"):
            shutil.copyfile(source, self.project / source.name)
        self.database = self.project / "maps.sqlite3"
        self.rates = Rates("0.7", "50.33", 2, 2)
        with closing(Ledger(self.database)) as db:
            db.configure(self.rates)
            db.socket()
            db.start()
            db.defeat()
            db.collect()
            db.socket()

    def command(self, *args):
        return subprocess.run(
            [sys.executable, self.project / "app.py", *args],
            check=False,
            cwd=self.cwd,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_reset_only_affects_project_journal(self):
        result = self.command("--reset-history")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.cwd / "maps.sqlite3").exists())
        self.assertFalse((self.project / "map-device.lock").exists())
        with closing(Ledger(self.database)) as db:
            self.assertEqual(db.rates, self.rates)
            self.assertEqual(db.history(), [])
            self.assertEqual(db.balance, Coins(1, 29))
            self.assertEqual(db.state.phase, "socketed")
        result = self.command("--reset-test-data")
        self.assertEqual(result.returncode, 0, result.stderr)
        with closing(Ledger(self.database)) as db:
            self.assertEqual(db.rates, self.rates)
            self.assertEqual(db.balance, Coins())
            self.assertEqual(db.state.phase, "idle")

    def test_reset_respects_running_widget_lock(self):
        from PySide6.QtCore import QLockFile

        lock = QLockFile(str(self.project / "map-device.lock"))
        self.assertTrue(lock.tryLock(0))
        self.addCleanup(lock.unlock)
        result = self.command("--reset-history")
        self.assertEqual(result.returncode, 1)
        self.assertIn("already open", result.stderr)
        with closing(Ledger(self.database)) as db:
            self.assertEqual(len(db.history()), 1)
