"""Preflight size limits for source files used by the backup command."""
import argparse
import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "scripts" / "data_backup.py"


def load_backup_module():
    spec = importlib.util.spec_from_file_location("dsh017_backup_source_limits", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BackupSourceSizeLimitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="dsh017-backup-source-limits-")
        self.root = Path(self.temp.name)
        self.data_dir = self.root / "data"
        self.preset_dir = self.root / "presets"
        self.backup_dir = self.root / "backups"
        self.data_dir.mkdir()
        self.preset_dir.mkdir()
        self.db_path = self.data_dir / "bili_data.db"
        with sqlite3.connect(self.db_path) as connection:
            connection.execute("CREATE TABLE backup_probe (value TEXT NOT NULL)")
            connection.execute("INSERT INTO backup_probe VALUES (?)", ("small database",))
        self.args = argparse.Namespace(
            data_dir=str(self.data_dir),
            db_path=str(self.db_path),
            preset_dir=str(self.preset_dir),
            backup_dir=str(self.backup_dir),
        )

    def tearDown(self):
        self.temp.cleanup()

    def _assert_rejected_before_open(self, oversized_path, expected_message):
        original_open = Path.open

        def guarded_open(path, *args, **kwargs):
            if path == oversized_path:
                raise AssertionError("oversized source was opened before its size check")
            return original_open(path, *args, **kwargs)

        module = load_backup_module()
        with patch.object(module, "MAX_FILE_BYTES", 64 * 1024), \
             patch.object(Path, "open", new=guarded_open):
            with self.assertRaisesRegex(module.BackupError, expected_message):
                module._backup(self.args)

    def test_oversized_provider_metadata_is_rejected_before_reading(self):
        provider_config = self.data_dir / "providers.json"
        provider_config.write_text(
            json.dumps([{"id": "provider", "name": "x" * (70 * 1024)}]),
            encoding="utf-8",
        )
        self._assert_rejected_before_open(
            provider_config,
            "file exceeds backup size limit: providers.json",
        )

    def test_oversized_preset_is_rejected_before_reading(self):
        preset = self.preset_dir / "Large.txt"
        preset.write_text("x" * (70 * 1024), encoding="utf-8")
        self._assert_rejected_before_open(
            preset,
            "file exceeds backup size limit: presets/Large.txt",
        )

    def test_oversized_sqlite_snapshot_is_rejected_before_integrity_scan(self):
        with sqlite3.connect(self.db_path) as connection:
            connection.execute(
                "INSERT INTO backup_probe VALUES (?)",
                ("x" * (16 * 1024),),
            )
        self.assertGreater(self.db_path.stat().st_size, 4096)

        module = load_backup_module()
        with patch.object(module, "MAX_FILE_BYTES", 4096), \
             patch.object(module, "_integrity_check") as integrity_check:
            with self.assertRaisesRegex(
                module.BackupError,
                "file exceeds backup size limit: database.sqlite3",
            ):
                module._backup(self.args)
        integrity_check.assert_not_called()


if __name__ == "__main__":
    unittest.main()
