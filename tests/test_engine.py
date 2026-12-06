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
        self.max_messages = 100
        self.max_batches_per_run: int | None = None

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

    def test_provider_limit_splits_work_into_incremental_batches(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            memory_path = root / "memory.json"
            memory = TranslationMemory(memory_path)
            for key in ("one", "two", "zzz"):
                memory.upsert(TranslationEntry.create(key=key, source=key, source_location="a.json"))
            memory.save()
            provider = FakeProvider()
            provider.max_messages = 2
            count, issues = translate_pending(provider=provider, memory_path=memory_path,
                                              pending_path=root / "pending.json")
            self.assertEqual((count, issues), (3, ()))
            self.assertEqual([len(keys) for keys, _ in provider.calls], [2, 1])

    def test_provider_can_limit_batches_per_run_and_resume_without_retranslation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            memory_path = root / "memory.json"
            memory = TranslationMemory(memory_path)
            for key in ("one", "two", "zzz"):
                memory.upsert(TranslationEntry.create(key=key, source=key, source_location="a.json"))
            memory.save()
            provider = FakeProvider()
            provider.max_messages = 2
            provider.max_batches_per_run = 1
            pending = root / "pending.json"

            count, issues = translate_pending(provider=provider, memory_path=memory_path,
                                              pending_path=pending)
            self.assertEqual((count, issues), (2, ()))
            self.assertEqual(provider.calls, [(["one", "two"], "zh-TW")])
            self.assertEqual([entry["key"] for entry in json.loads(
                pending.read_text(encoding="utf-8"))["entries"]], ["zzz"])

            count, issues = translate_pending(provider=provider, memory_path=memory_path,
                                              pending_path=pending)
            self.assertEqual((count, issues), (1, ()))
            self.assertEqual(provider.calls[-1], (["zzz"], "zh-TW"))
            self.assertEqual(json.loads(pending.read_text(encoding="utf-8"))["entries"], [])

    def test_successful_batches_are_saved_before_a_later_batch_fails(self):
        class FailsOnSecondBatch(FakeProvider):
            def translate(self, messages, *, target_locale, terminology):
                self.calls.append(([message.key for message in messages], target_locale))
                if len(self.calls) == 2:
                    raise RuntimeError("模擬第二批中斷")
                return {message.key: "譯文" for message in messages}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            memory_path = root / "memory.json"
            memory = TranslationMemory(memory_path)
            for key in ("one", "two"):
                memory.upsert(TranslationEntry.create(key=key, source=key, source_location="a.json"))
            memory.save()
            provider = FailsOnSecondBatch()
            provider.max_messages = 1
            pending_path = root / "pending.json"
            with self.assertRaisesRegex(RuntimeError, "模擬第二批中斷"):
                translate_pending(provider=provider, memory_path=memory_path,
                                  pending_path=pending_path)
            saved = TranslationMemory(memory_path)
            self.assertEqual(saved.get("one").status, "translated")
            self.assertEqual(saved.get("two").status, "pending")
            unresolved = json.loads(pending_path.read_text(encoding="utf-8"))["entries"]
            self.assertEqual([entry["key"] for entry in unresolved], ["two"])

    def test_partial_batch_progress_is_saved_and_remaining_strings_stay_queued(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            memory_path = root / "memory.json"
            memory = TranslationMemory(memory_path)
            memory.upsert(TranslationEntry.create(key="first", source="First", source_location="a.json"))
            memory.upsert(TranslationEntry.create(key="second", source="Second", source_location="a.json"))
            memory.save()

            class PartialProvider:
                name = "partial"
                requires_paid = True

                def translate(self, messages, *, target_locale, terminology):
                    return {messages[0].key: "第一"}

            pending = root / "pending.json"
            count, issues = translate_pending(provider=PartialProvider(), memory_path=memory_path,
                                              pending_path=pending)
            self.assertEqual(count, 1)
            self.assertEqual([(issue.key, issue.code) for issue in issues], [("second", "missing")])
            updated = TranslationMemory(memory_path)
            self.assertEqual(updated.get("first").translation, "第一")
            self.assertEqual(updated.get("first").status, "translated")
            self.assertEqual(updated.get("second").status, "pending")
            remaining = json.loads(pending.read_text(encoding="utf-8"))["entries"]
            self.assertEqual([entry["key"] for entry in remaining], ["second"])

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
