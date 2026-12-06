"""依少量中繼資料判斷 App 技術，不建置或安裝 App。"""

from __future__ import annotations

import json
from pathlib import Path


def detect_technologies(repository_root: str | Path) -> tuple[str, ...]:
    root = Path(repository_root)
    found: set[str] = set()
    package_json = root / "package.json"
    if package_json.is_file():
        try:
            package = json.loads(package_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            package = {}
        dependencies = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
        if "react" in dependencies:
            found.add("react")
        if "vue" in dependencies:
            found.add("vue")
        if "electron" in dependencies:
            found.add("electron")
    if (root / "pyproject.toml").is_file() or (root / "setup.py").is_file():
        found.add("python")
    if any(root.rglob("*.po")) or any(root.rglob("*.pot")):
        found.add("gettext")
    return tuple(sorted(found))
