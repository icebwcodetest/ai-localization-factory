import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_localization_factory.ledger import (
    initialize_records,
    record_failure,
    record_release,
    record_sync,
    record_test,
    record_task,
)


class LedgerTests(unittest.TestCase):
    def test_repeated_identical_task_does_not_create_history_noise(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initialize_records(root, upstream="example/app", ref="main",
                               translation_repository="icebw/app-zh-tw", name="App")
            record_task(root, task="同步", state="無差異", details={"pending": 0})
            before = (root / "TASK_STATE.json").read_text(encoding="utf-8")
            record_task(root, task="同步", state="無差異", details={"pending": 0})
            self.assertEqual((root / "TASK_STATE.json").read_text(encoding="utf-8"), before)

    def test_repeated_no_change_sync_does_not_rewrite_status_or_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initialize_records(root, upstream="example/app", ref="main",
                               translation_repository="icebw/app-zh-tw", name="App")
            timestamps = iter(("2026-01-01T00:00:01Z", "2026-01-01T00:00:02Z",
                               "2026-01-01T00:00:03Z", "2026-01-01T00:00:04Z"))
            with patch("ai_localization_factory.ledger.now_utc", side_effect=lambda: next(timestamps)):
                record_sync(root, source_root="upstream/locales", added=0, changed=0,
                            removed=0, queue_size=0, no_changes=True)
                status_before = (root / "SYNC_STATUS.json").read_text(encoding="utf-8")
                task_before = (root / "TASK_STATE.json").read_text(encoding="utf-8")
                record_sync(root, source_root="upstream/locales", added=0, changed=0,
                            removed=0, queue_size=0, no_changes=True)
            self.assertEqual((root / "SYNC_STATUS.json").read_text(encoding="utf-8"), status_before)
            self.assertEqual((root / "TASK_STATE.json").read_text(encoding="utf-8"), task_before)

    def test_project_records_track_sync_test_and_release_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initialize_records(root, upstream="example/app", ref="main",
                               translation_repository="icebw/app-zh-tw",
                               name="App", catalog_path="src/locales")
            original_changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
            record_sync(root, source_root="upstream/src/locales", added=1, changed=0,
                        removed=0, queue_size=1, no_changes=False)
            status = json.loads((root / "SYNC_STATUS.json").read_text(encoding="utf-8"))
            self.assertEqual(status["upstream"], "example/app")
            self.assertEqual(status["last_result"]["added"], 1)
            self.assertNotEqual((root / "CHANGELOG.md").read_text(encoding="utf-8"), original_changelog)
            record_test(root, task="health", passed=True, checks=["memory"])
            record_release(root, release_id="r-0123456789abcdef", files=1)
            changelog_after_release = (root / "CHANGELOG.md").read_text(encoding="utf-8")
            self.assertFalse(record_release(root, release_id="r-0123456789abcdef", files=1))
            self.assertEqual((root / "CHANGELOG.md").read_text(encoding="utf-8"),
                             changelog_after_release)
            self.assertEqual(json.loads((root / "TEST_REPORT.json").read_text())["state"], "通過")
            self.assertEqual(len(json.loads((root / "RELEASE_HISTORY.json").read_text())["releases"]), 1)

    def test_failures_are_persisted_for_resume_and_health_audit(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            initialize_records(root, upstream="example/app", ref="main",
                               translation_repository="icebw/app-zh-tw", name="App")
            record_failure(root, task="翻譯記憶與發布健康檢查", error="測試錯誤")
            task = json.loads((root / "TASK_STATE.json").read_text(encoding="utf-8"))
            report = json.loads((root / "TEST_REPORT.json").read_text(encoding="utf-8"))
            self.assertEqual(task["state"], "失敗")
            self.assertIn("測試錯誤", report["issues"])


if __name__ == "__main__":
    unittest.main()
