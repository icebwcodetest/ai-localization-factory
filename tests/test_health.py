import tempfile
import unittest
from pathlib import Path

from ai_localization_factory.health import inspect_memory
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


if __name__ == "__main__":
    unittest.main()
