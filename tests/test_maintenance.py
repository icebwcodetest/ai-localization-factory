import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from ai_localization_factory.maintenance import compact_translation_data
from ai_localization_factory.memory import TranslationEntry, TranslationMemory


class MaintenanceTests(unittest.TestCase):
    def test_compaction_rebuilds_queue_and_preserves_all_translation_history(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            memory_path = root / "memory.json"
            memory = TranslationMemory(memory_path)
            memory.upsert(TranslationEntry.create(key="pending", source="Pending",
                                                  source_location="en.json"))
            memory.upsert(TranslationEntry.create(key="candidate", source="Candidate",
                                                  translation="候選", source_location="en.json",
                                                  status="candidate"))
            locked = TranslationEntry.create(key="locked", source="Locked", translation="人工譯文",
                                             source_location="en.json", status="locked",
                                             human_confirmed=True)
            memory.upsert(locked)
            stale = TranslationEntry.create(key="stale", source="Changed", translation="舊譯",
                                            source_location="en.json", status="stale")
            memory.upsert(replace(stale, previous_translation="舊譯"))
            memory.upsert(TranslationEntry.create(key="removed", source="Removed",
                                                  translation="已移除譯文", source_location="en.json",
                                                  status="removed"))
            memory.save()
            original_memory = memory_path.read_bytes()
            pending_path = root / "pending.json"
            pending_path.write_text('{"entries":[{"obsolete":true}]}', encoding="utf-8")

            result = compact_translation_data(memory_path=memory_path, pending_path=pending_path)
            rebuilt = json.loads(pending_path.read_text(encoding="utf-8"))["entries"]
            self.assertEqual([entry["key"] for entry in rebuilt], ["candidate", "pending", "stale"])
            self.assertEqual(result["pending"], 3)
            self.assertEqual(result["entries"], 5)
            compacted = TranslationMemory(memory_path)
            self.assertEqual(compacted.get("locked"), locked)
            self.assertEqual(compacted.get("removed").translation, "已移除譯文")
            self.assertEqual(compacted.get("stale").previous_translation, "舊譯")
            self.assertEqual(compacted.get("pending").status, "pending")
            self.assertEqual(len(result["changed_files"]), 1)
            self.assertEqual(original_memory, memory_path.read_bytes())

            second = compact_translation_data(memory_path=memory_path, pending_path=pending_path)
            self.assertEqual(second["changed_files"], [])


if __name__ == "__main__":
    unittest.main()
