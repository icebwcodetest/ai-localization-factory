import tempfile
import unittest
import struct
import importlib.util
from pathlib import Path

from ai_localization_factory.adapters.formats import UnsupportedFormatError, extract_catalog


class FormatAdapterTests(unittest.TestCase):
    def test_json_and_arb_extract_nested_user_strings(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "messages.arb"
            path.write_text('{"@@locale":"en","save":"Save","@save":{"description":"button"},"menu":{"open":"Open"}}', encoding="utf-8")
            messages = extract_catalog(path, root)
            self.assertEqual({message.source for message in messages}, {"Save", "Open"})
            self.assertTrue(all(message.location.startswith("messages.arb:") for message in messages))

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "YAML Adapter 選用 PyYAML")
    def test_yaml_extracts_nested_strings_when_optional_dependency_is_installed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "messages.yaml"
            path.write_text("menu:\n  save: Save\n", encoding="utf-8")
            messages = extract_catalog(path, root)
            self.assertEqual(messages[0].source, "Save")
            self.assertTrue(messages[0].key.endswith(":/menu/save"))

    def test_properties_extracts_escaped_values_and_locations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "messages.properties"
            path.write_text("# comment\nhello = Hello\\u0021\n", encoding="utf-8")
            messages = extract_catalog(path, root)
            self.assertEqual(messages[0].source, "Hello!")
            self.assertTrue(messages[0].location.endswith(":2"))

    def test_po_extracts_context_and_plural_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "messages.po"
            path.write_text('msgctxt "menu"\nmsgid "File"\nmsgstr "Datei"\n\nmsgid "item"\nmsgid_plural "items"\nmsgstr[0] ""\nmsgstr[1] ""\n', encoding="utf-8")
            messages = extract_catalog(path, root)
            self.assertEqual(messages[0].context, "menu")
            self.assertEqual(messages[1].source, "item | items")

    def test_resx_extracts_named_values(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "Strings.resx"
            path.write_text('<root><data name="Save"><value>Save file</value></data></root>', encoding="utf-8")
            messages = extract_catalog(path, root)
            self.assertEqual((messages[0].key.split(":")[-1], messages[0].source), ("Save", "Save file"))

    def test_xliff_extracts_source_with_unit_id(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "messages.xlf"
            path.write_text('<xliff><file><body><trans-unit id="save"><source>Save</source></trans-unit></body></file></xliff>', encoding="utf-8")
            messages = extract_catalog(path, root)
            self.assertTrue(messages[0].key.endswith(":save"))
            self.assertEqual(messages[0].source, "Save")

    def test_mo_extracts_source_message_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "messages.mo"
            originals = [b"", b"Save"]
            translations = [b"Content-Type: text/plain; charset=UTF-8\n", "儲存".encode()]
            count = len(originals)
            original_offset = 28
            translation_offset = original_offset + count * 8
            string_offset = translation_offset + count * 8
            original_table = bytearray()
            translation_table = bytearray()
            original_data = bytearray()
            translation_data = bytearray()
            for value in originals:
                original_table.extend(struct.pack("<2I", len(value), string_offset + len(original_data)))
                original_data.extend(value + b"\0")
            for value in translations:
                translation_table.extend(struct.pack("<2I", len(value), string_offset + len(original_data) + len(translation_data)))
                translation_data.extend(value + b"\0")
            header = struct.pack("<7I", 0x950412DE, 0, count, original_offset,
                                 translation_offset, 0, 0)
            path.write_bytes(header + original_table + translation_table + original_data + translation_data)
            messages = extract_catalog(path, root)
            self.assertEqual([message.source for message in messages], ["Save"])

    def test_rejects_paths_outside_repository(self):
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as outside:
            with self.assertRaises(ValueError):
                extract_catalog(Path(outside) / "messages.json", directory)

    def test_unknown_extension_is_explicit(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "messages.txt"
            path.write_text("text", encoding="utf-8")
            with self.assertRaises(UnsupportedFormatError):
                extract_catalog(path, directory)


if __name__ == "__main__":
    unittest.main()
