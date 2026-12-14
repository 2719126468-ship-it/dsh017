import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "data_backup.py"


class BackupOutputSymlinkAncestorTests(unittest.TestCase):
    def test_backup_rejects_missing_output_below_symlinked_parent_before_mkdir(self):
        with tempfile.TemporaryDirectory(prefix="dsh017-backup-link-") as name:
            root = Path(name)
            data = root / "data"
            presets = root / "presets"
            external = root / "external"
            link = root / "backup-link"
            data.mkdir()
            presets.mkdir()
            external.mkdir()
            with sqlite3.connect(data / "bili_data.db") as connection:
                connection.execute("CREATE TABLE sample (value TEXT)")
                connection.execute("INSERT INTO sample VALUES ('preserve')")
            link.symlink_to(external, target_is_directory=True)
            backup_dir = link / "new-backups"

            result = subprocess.run(
                [
                    sys.executable, str(TOOL), "backup",
                    "--data-dir", str(data),
                    "--db-path", str(data / "bili_data.db"),
                    "--preset-dir", str(presets),
                    "--backup-dir", str(backup_dir),
                ],
                cwd=ROOT, text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("backup path must not contain symlinks", result.stderr)
            self.assertFalse((external / "new-backups").exists())


if __name__ == "__main__":
    unittest.main()
