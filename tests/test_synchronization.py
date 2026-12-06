import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from ai_localization_factory.synchronization import synchronize_catalogs
from ai_localization_factory.memory import TranslationMemory


class SynchronizationTests(unittest.TestCase):
    def test_initial_sync_builds_memory_and_queue_then_noops(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "upstream" / "locales"
            source.mkdir(parents=True)
            (source / "en.json").write_text('{"save":"Save","menu":{"open":"Open"}}', encoding="utf-8")
            memory = root / "localization" / "translation-memory.json"
            pending = root / "localization" / "pending-translations.json"
            first = synchronize_catalogs(source_root=source, memory_path=memory, pending_path=pending)
            self.assertTrue(first.changed)
            self.assertEqual(len(first.diff.added), 2)
            payload = json.loads(pending.read_text(encoding="utf-8"))
            self.assertEqual(len(payload["entries"]), 2)
            original_memory = memory.read_bytes()
            original_pending = pending.read_bytes()
            second = synchronize_catalogs(source_root=source, memory_path=memory, pending_path=pending)
            self.assertFalse(second.changed)
            self.assertEqual(memory.read_bytes(), original_memory)
            self.assertEqual(pending.read_bytes(), original_pending)

    def test_removed_entries_are_archived_not_requeued(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            catalog = source / "en.json"
            catalog.write_text('{"save":"Save"}', encoding="utf-8")
            memory = root / "memory.json"
            pending = root / "pending.json"
            synchronize_catalogs(source_root=source, memory_path=memory, pending_path=pending)
            catalog.write_text("{}", encoding="utf-8")
            result = synchronize_catalogs(source_root=source, memory_path=memory, pending_path=pending)
            self.assertEqual(result.diff.removed_keys, ("en.json:/save",))
            self.assertEqual(json.loads(pending.read_text(encoding="utf-8"))["entries"], [])
            memory_payload = json.loads(memory.read_text(encoding="utf-8"))
            self.assertEqual(memory_payload["entries"]["en.json:/save"]["status"], "removed")
            again = synchronize_catalogs(source_root=source, memory_path=memory, pending_path=pending)
            self.assertFalse(again.changed)

    def test_reappearing_translation_restores_human_locked_entry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            catalog = source / "en.json"
            catalog.write_text('{"save":"Save"}', encoding="utf-8")
            memory, pending = root / "memory.json", root / "pending.json"
            synchronize_catalogs(source_root=source, memory_path=memory, pending_path=pending)
            saved = TranslationMemory(memory)
            entry = saved.get("en.json:/save")
            saved.upsert(replace(entry, translation="儲存", status="locked", human_confirmed=True))
            saved.save()
            catalog.write_text("{}", encoding="utf-8")
            synchronize_catalogs(source_root=source, memory_path=memory, pending_path=pending)
            catalog.write_text('{"save":"Save"}', encoding="utf-8")
            restored = synchronize_catalogs(source_root=source, memory_path=memory, pending_path=pending)
            self.assertTrue(restored.changed)
            final = TranslationMemory(memory).get("en.json:/save")
            self.assertEqual(final.status, "locked")
            self.assertEqual(final.translation, "儲存")
            self.assertTrue(final.human_confirmed)


if __name__ == "__main__":
    unittest.main()
