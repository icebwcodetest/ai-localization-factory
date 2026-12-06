import unittest

from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.incremental import calculate_diff, synchronize_memory
from ai_localization_factory.memory import TranslationEntry, TranslationMemory


class IncrementalTests(unittest.TestCase):
    def test_only_additions_and_changed_sources_are_affected(self):
        memory = TranslationMemory("/nonexistent/test-memory.json")
        memory.upsert(TranslationEntry.create(key="keep", source="Keep", translation="保留",
                                              source_location="a.json", status="locked", human_confirmed=True))
        memory.upsert(TranslationEntry.create(key="edit", source="Old", translation="舊譯",
                                              source_location="b.json", status="translated"))
        messages = [ExtractedMessage("keep", "Keep", "a.json"),
                    ExtractedMessage("edit", "New", "b.json"),
                    ExtractedMessage("add", "New key", "c.json")]
        diff = calculate_diff(messages, memory)
        self.assertEqual([m.key for m in diff.added], ["add"])
        self.assertEqual([m.key for m in diff.changed], ["edit"])
        self.assertEqual([m.key for m in diff.unchanged], ["keep"])
        self.assertEqual(diff.affected_count, 2)
        synchronize_memory(diff, memory)
        self.assertEqual(memory.get("edit").translation, "舊譯")
        self.assertEqual(memory.get("edit").status, "stale")

    def test_duplicate_extracted_keys_are_rejected(self):
        message = ExtractedMessage("x", "Text", "a.json")
        with self.assertRaises(ValueError):
            calculate_diff([message, message], TranslationMemory("/nonexistent/test-memory.json"))

    def test_exact_translation_is_reused_only_as_unconfirmed_candidate(self):
        memory = TranslationMemory("/nonexistent/test-memory.json")
        memory.upsert(TranslationEntry.create(key="old", source="Save", translation="儲存",
                                              source_location="a.json", status="locked",
                                              human_confirmed=True))
        message = ExtractedMessage("new", "Save", "b.json")
        diff = calculate_diff([message], memory)
        synchronize_memory(diff, memory)
        suggestion = memory.get("new")
        self.assertEqual(suggestion.translation, "儲存")
        self.assertEqual(suggestion.status, "candidate")
        self.assertFalse(suggestion.human_confirmed)


if __name__ == "__main__":
    unittest.main()
