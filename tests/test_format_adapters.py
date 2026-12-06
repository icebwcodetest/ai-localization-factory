import tempfile
import unittest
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
