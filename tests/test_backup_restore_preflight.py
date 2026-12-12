"""Regression tests for side-effect-free restore destination preflight."""

from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "data_backup.py"


@unittest.skipUnless(hasattr(Path, "symlink_to"), "symbolic links are unavailable")
class RestorePreflightAtomicityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="dsh017-restore-preflight-")
        self.root = Path(self.temp.name)
        self.source_data = self.root / "source-data"
        self.source_presets = self.root / "source-presets"
        self.backup_dir = self.root / "backups"
        self.source_data.mkdir()
        self.source_presets.mkdir()
        with sqlite3.connect(self.source_data / "bili_data.db") as connection:
            connection.execute("CREATE TABLE probe (value TEXT NOT NULL)")
            connection.execute("INSERT INTO probe VALUES ('preserve-source')")
        result = subprocess.run(
            [
                sys.executable, str(TOOL), "backup",
                "--data-dir", str(self.source_data),
                "--db-path", str(self.source_data / "bili_data.db"),
                "--preset-dir", str(self.source_presets),
                "--backup-dir", str(self.backup_dir),
            ],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.archive = Path(result.stdout.strip())
        self.assertTrue(self.archive.is_file())

    def tearDown(self):
        self.temp.cleanup()

    def restore(self, data_dir, preset_dir):
        return subprocess.run(
            [
                sys.executable, str(TOOL), "restore",
                "--archive", str(self.archive),
                "--data-dir", str(data_dir),
                "--preset-dir", str(preset_dir),
            ],
            cwd=ROOT, text=True, capture_output=True, check=False,
        )

    def test_symlinked_preset_destination_does_not_create_data_destination(self):
        outside = self.root / "outside-presets"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_text("user-owned", encoding="utf-8")
        data_target = self.root / "must-not-be-created-data"
        preset_target = self.root / "preset-link"
        try:
            preset_target.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest("directory symlinks are unavailable: " + str(exc))

        result = self.restore(data_target, preset_target)

        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertFalse(data_target.exists(), "preflight failure must precede all destination creation")
        self.assertTrue(preset_target.is_symlink())
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "user-owned")

    def test_symlinked_data_destination_does_not_create_preset_destination(self):
        outside = self.root / "outside-data"
        outside.mkdir()
        sentinel = outside / "keep.txt"
        sentinel.write_text("user-owned", encoding="utf-8")
        data_target = self.root / "data-link"
        preset_target = self.root / "must-not-be-created-presets"
        try:
            data_target.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest("directory symlinks are unavailable: " + str(exc))

        result = self.restore(data_target, preset_target)

        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertTrue(data_target.is_symlink())
        self.assertFalse(preset_target.exists(), "preflight failure must precede all destination creation")
        self.assertEqual(sentinel.read_text(encoding="utf-8"), "user-owned")


if __name__ == "__main__":
    unittest.main()
