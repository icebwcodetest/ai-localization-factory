import json
import tempfile
import unittest
from pathlib import Path

from ai_localization_factory.adapters.discovery import detect_technologies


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


if __name__ == "__main__":
    unittest.main()
