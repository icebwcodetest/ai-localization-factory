import json
import tempfile
import unittest
from pathlib import Path

from ai_localization_factory.adapters.discovery import detect_technologies
from ai_localization_factory.analyzer import analyze_repository


class DiscoveryTests(unittest.TestCase):
    def test_detects_frameworks_from_package_metadata_without_installing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "package.json").write_text(json.dumps({
                "dependencies": {"react": "^19", "electron": "^40"},
                "devDependencies": {"vue": "^3"},
            }), encoding="utf-8")
            self.assertEqual(detect_technologies(root), ("electron", "react", "vue"))

    def test_python_project_is_detected_from_metadata_file(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "pyproject.toml").write_text("[project]", encoding="utf-8")
            self.assertEqual(detect_technologies(directory), ("python",))

    def test_analyzer_reports_existing_catalogs_and_source_only_apps(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "src").mkdir()
            (root / "src/app.py").write_text("print('hello')", encoding="utf-8")
            report = analyze_repository(root)
            self.assertEqual(report.technologies, ("python",))
            self.assertTrue(report.source_only_localization)
            (root / "locales").mkdir()
            (root / "locales/en.json").write_text('{"hello":"Hello"}', encoding="utf-8")
            report = analyze_repository(root)
            self.assertEqual(report.localization_files, ("locales/en.json",))
            self.assertFalse(report.source_only_localization)


if __name__ == "__main__":
    unittest.main()
