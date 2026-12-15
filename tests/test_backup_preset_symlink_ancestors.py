"""Regression coverage for symlinked ancestors of the preset backup source."""
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "data_backup.py"


@unittest.skipUnless(hasattr(Path, "symlink_to"), "symbolic links are unavailable")
class BackupPresetSymlinkAncestorTests(unittest.TestCase):
    def test_backup_rejects_preset_below_symlinked_parent_before_creating_archive(self):
        with tempfile.TemporaryDirectory(prefix="dsh017-preset-link-") as name:
            root = Path(name)
            data = root / "data"
            external = root / "external-presets"
            link = root / "preset-link"
            backup_dir = root / "backups"
            data.mkdir()
            external.mkdir()
            with sqlite3.connect(data / "bili_data.db") as connection:
                connection.execute("CREATE TABLE sample (value TEXT)")
                connection.execute("INSERT INTO sample VALUES ('preserve')")

            (external / "Writing.txt").write_text("synthetic preset", encoding="utf-8")
            try:
                link.symlink_to(external, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest("directory symlinks are unavailable: " + str(exc))

            preset_dir = link / "presets"
            result = subprocess.run(
                [
                    sys.executable, str(TOOL), "backup",
                    "--data-dir", str(data),
                    "--db-path", str(data / "bili_data.db"),
                    "--preset-dir", str(preset_dir),
                    "--backup-dir", str(backup_dir),
                ],
                cwd=ROOT, text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("preset directory path must not contain symlinks", result.stderr)
            self.assertFalse(backup_dir.exists(), "invalid source paths must be rejected before archive directory creation")
            self.assertEqual((external / "Writing.txt").read_text(encoding="utf-8"), "synthetic preset")


if __name__ == "__main__":
    unittest.main()
