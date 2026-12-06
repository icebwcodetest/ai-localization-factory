import json
import tempfile
import unittest
from pathlib import Path

from ai_localization_factory.engine import translate_pending
from ai_localization_factory.memory import TranslationEntry, TranslationMemory


class FakeProvider:
    name = "fake"
    requires_paid = False

    def __init__(self):
        self.calls = []

    def translate(self, messages, *, target_locale, terminology):
        self.calls.append(([message.key for message in messages], target_locale))
        return {message.key: "譯文" for message in messages}


class TranslationEngineTests(unittest.TestCase):
    def test_translates_only_pending_incremental_entries_and_rewrites_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            memory_path = root / "memory.json"
            memory = TranslationMemory(memory_path)
            memory.upsert(TranslationEntry.create(key="new", source="New", source_location="a.json"))
            memory.upsert(TranslationEntry.create(key="same", source="Same", translation="相同",
                                                  source_location="a.json", status="locked",
                                                  human_confirmed=True))
            memory.save()
            provider = FakeProvider()
            pending = root / "pending.json"
            count, issues = translate_pending(provider=provider, memory_path=memory_path,
                                              pending_path=pending)
            self.assertEqual((count, issues), (1, ()))
            self.assertEqual(provider.calls, [(["new"], "zh-TW")])
            updated = TranslationMemory(memory_path)
            self.assertEqual(updated.get("new").status, "translated")
            self.assertEqual(updated.get("same").translation, "相同")
            self.assertEqual(json.loads(pending.read_text(encoding="utf-8"))["entries"], [])

    def test_stale_manual_translation_is_not_overwritten_or_sent_to_provider(self):
        with tempfile.TemporaryDirectory() as directory:
            memory_path = Path(directory) / "memory.json"
            memory = TranslationMemory(memory_path)
            memory.upsert(TranslationEntry.create(key="old", source="Old", translation="舊譯",
                                                  source_location="a.json", status="locked",
                                                  human_confirmed=True))
            memory.update_source(key="old", source="Changed", source_location="a.json")
            memory.save()
            provider = FakeProvider()
            count, _ = translate_pending(provider=provider, memory_path=memory_path,
                                         pending_path=Path(directory) / "pending.json")
            self.assertEqual(count, 0)
            self.assertFalse(provider.calls)
            self.assertEqual(TranslationMemory(memory_path).get("old").translation, "舊譯")


if __name__ == "__main__":
    unittest.main()
