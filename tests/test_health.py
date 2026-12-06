import json
import tempfile
import unittest
from pathlib import Path

from ai_localization_factory.health import inspect_memory, inspect_release
from ai_localization_factory.memory import TranslationEntry, TranslationMemory


class HealthTests(unittest.TestCase):
    def test_reports_status_counts_and_detects_placeholder_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.json"
            memory = TranslationMemory(path)
            memory.upsert(TranslationEntry.create(key="x", source="Hi {name}", translation="你好 {user}",
                                                  source_location="a.json", status="translated"))
            memory.save()
            counts, issues = inspect_memory(path)
            self.assertEqual(counts["translated"], 1)
            self.assertIn("placeholder-mismatch", issues[0])

    def test_accepts_valid_locked_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "memory.json"
            memory = TranslationMemory(path)
            memory.upsert(TranslationEntry.create(key="x", source="Save", translation="儲存",
                                                  source_location="a.json", status="locked",
                                                  human_confirmed=True))
            memory.save()
            counts, issues = inspect_memory(path)
            self.assertEqual(counts["locked"], 1)
            self.assertFalse(issues)

    def test_release_health_detects_missing_manifest_and_passes_valid_release(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "current-release.json").write_text(
                '{"release_id":"r-0123456789abcdef","previous":[]}', encoding="utf-8")
            self.assertTrue(inspect_release(root))
            release = root / "releases/r-0123456789abcdef"
            locale_file = release / "locales/zh-TW/en.json"
            locale_file.parent.mkdir(parents=True)
            locale_file.write_text('{"save":"儲存"}', encoding="utf-8")
            (release / "release-manifest.json").write_text(
                json.dumps({"release_id":"r-0123456789abcdef","locale":"zh-TW",
                            "files":["locales/zh-TW/en.json"]}), encoding="utf-8")
            self.assertFalse(inspect_release(root))


if __name__ == "__main__":
    unittest.main()
