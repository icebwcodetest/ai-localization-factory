import json
import tempfile
import unittest
from pathlib import Path

from ai_localization_factory.memory import TranslationEntry, TranslationMemory


class MemoryTests(unittest.TestCase):
    def test_round_trip_persists_translation_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "localization" / "translation-memory.json"
            memory = TranslationMemory(path)
            entry = TranslationEntry.create(key="menu.save", source="Save", translation="儲存",
                                            source_location="src/menu.json", context="按鈕")
            memory.upsert(entry)
            memory.save()
            loaded = TranslationMemory(path).get("menu.save")
            self.assertEqual(loaded.translation, "儲存")
            self.assertEqual(loaded.locale, "zh-TW")
            self.assertEqual(loaded.source_location, "src/menu.json")
            self.assertEqual(loaded.context, "按鈕")
            self.assertEqual(loaded.source_hash, entry.source_hash)

    def test_human_locked_entry_cannot_be_overwritten(self):
        locked = TranslationEntry.create(key="x", source="Open", translation="開啟",
                                         source_location="a.json", status="locked", human_confirmed=True)
        proposal = TranslationEntry.create(key="x", source="Open", translation="打開",
                                           source_location="a.json", status="candidate")
        with tempfile.TemporaryDirectory() as directory:
            memory = TranslationMemory(Path(directory) / "memory.json")
            self.assertTrue(memory.upsert(locked))
            self.assertFalse(memory.upsert(proposal))
            self.assertEqual(memory.get("x").translation, "開啟")

    def test_changed_source_keeps_old_translation_as_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = TranslationMemory(Path(directory) / "memory.json")
            memory.upsert(TranslationEntry.create(key="x", source="Open", translation="開啟",
                                                  source_location="a.json", status="locked", human_confirmed=True))
            stale = memory.update_source(key="x", source="Open file", source_location="a.json")
            self.assertEqual(stale.translation, "開啟")
            self.assertEqual(stale.status, "stale")
            self.assertTrue(stale.human_confirmed)
            self.assertEqual(stale.previous_translation, "開啟")
            payload = json.loads(json.dumps(stale.__dict__))
            self.assertEqual(payload["source"], "Open file")


if __name__ == "__main__":
    unittest.main()
