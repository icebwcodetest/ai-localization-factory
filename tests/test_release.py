import json
import tempfile
import unittest
from pathlib import Path

from ai_localization_factory.memory import TranslationEntry, TranslationMemory
from ai_localization_factory.release import publish_json_overlays, rollback_release


class ReleaseTests(unittest.TestCase):
    def test_publishes_only_locked_translations_and_rolls_back_pointer(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "upstream"
            source.mkdir()
            (source / "en.json").write_text('{"save":"Save","cancel":"Cancel"}', encoding="utf-8")
            memory_path = root / "localization/translation-memory.json"
            memory = TranslationMemory(memory_path)
            memory.upsert(TranslationEntry.create(key="en.json:/save", source="Save", translation="儲存",
                                                  source_location="en.json:/save", status="locked",
                                                  human_confirmed=True))
            memory.upsert(TranslationEntry.create(key="en.json:/cancel", source="Cancel",
                                                  source_location="en.json:/cancel"))
            memory.save()
            output = root / "locale-repo"
            first = publish_json_overlays(source_root=source, memory_path=memory_path, output_root=output)
            translated = json.loads((Path(first["path"]) / "locales/zh-TW/en.json").read_text(encoding="utf-8"))
            self.assertEqual(translated, {"save": "儲存", "cancel": "Cancel"})

            memory.upsert(TranslationEntry.create(key="en.json:/cancel", source="Cancel", translation="取消",
                                                  source_location="en.json:/cancel", status="translated"))
            memory.save()
            second = publish_json_overlays(source_root=source, memory_path=memory_path, output_root=output)
            self.assertNotEqual(first["release_id"], second["release_id"])
            self.assertEqual(rollback_release(output_root=output), first["release_id"])
            current = json.loads((output / "current-release.json").read_text(encoding="utf-8"))
            self.assertEqual(current["release_id"], first["release_id"])

    def test_skips_release_when_there_are_no_confirmed_translations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            (source / "en.json").write_text('{"save":"Save"}', encoding="utf-8")
            result = publish_json_overlays(source_root=source,
                                           memory_path=root / "memory.json", output_root=root / "output")
            self.assertEqual(result["release_id"], "")

    def test_refuses_to_publish_when_upstream_source_changed_after_last_sync(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            source.mkdir()
            catalog = source / "en.json"
            catalog.write_text('{"save":"Save"}', encoding="utf-8")
            memory = TranslationMemory(root / "memory.json")
            memory.upsert(TranslationEntry.create(key="en.json:/save", source="Save", translation="儲存",
                                                  source_location="en.json:/save", status="locked",
                                                  human_confirmed=True))
            memory.save()
            catalog.write_text('{"save":"Save file"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "拒絕覆蓋"):
                publish_json_overlays(source_root=source, memory_path=root / "memory.json",
                                      output_root=root / "locale-repo")


if __name__ == "__main__":
    unittest.main()
