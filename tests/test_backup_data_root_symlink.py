import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "data_backup.py"


class BackupDataRootSymlinkTests(unittest.TestCase):
    def test_backup_rejects_data_directory_below_symlinked_parent_before_writing(self):
        with tempfile.TemporaryDirectory(prefix="dsh017-data-root-link-") as temp:
            root = Path(temp)
            external = root / "external"
            external.mkdir()
            link = root / "linked"
            try:
                link.symlink_to(external, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest("directory symlinks are unavailable: " + str(exc))

            data_dir = link / "new-data"
            backup_dir = root / "backups"
            result = subprocess.run(
                [
                    sys.executable, str(TOOL), "backup",
                    "--data-dir", str(data_dir),
                    "--db-path", str(data_dir / "bili_data.db"),
                    "--preset-dir", str(root / "presets"),
                    "--backup-dir", str(backup_dir),
                ],
                cwd=ROOT, text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn("data directory path must not contain symlinks", result.stderr)
            self.assertFalse(data_dir.exists())
            self.assertFalse((external / "new-data").exists())
            self.assertFalse(backup_dir.exists())


if __name__ == "__main__":
    unittest.main()
