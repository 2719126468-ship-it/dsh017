import subprocess
import sys
import tempfile
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "data_backup.py"


class RestoreArchiveSymlinkAncestorTests(unittest.TestCase):
    def test_restore_rejects_archive_below_symlinked_parent_before_creating_destinations(self):
        with tempfile.TemporaryDirectory(prefix="dsh017-archive-link-") as temp:
            root = Path(temp)
            external = root / "external"
            external.mkdir()
            archive = external / "backup.tar.gz"
            archive.write_bytes(b"not a valid archive")
            link = root / "archive-link"
            try:
                link.symlink_to(external, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest("directory symlinks are unavailable: " + str(exc))

            data_dir = root / "restored-data"
            preset_dir = root / "restored-presets"
            result = subprocess.run(
                [
                    sys.executable, str(TOOL), "restore",
                    "--archive", str(link / archive.name),
                    "--data-dir", str(data_dir),
                    "--preset-dir", str(preset_dir),
                ],
                cwd=ROOT, text=True, capture_output=True, check=False,
            )

            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn(
                "backup archive path must not contain symlinks",
                result.stderr,
            )
            self.assertFalse(data_dir.exists())
            self.assertFalse(preset_dir.exists())


if __name__ == "__main__":
    unittest.main()
