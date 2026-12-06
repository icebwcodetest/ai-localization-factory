"""翻譯記憶健康檢查。"""

from __future__ import annotations

from collections import Counter
import json
import re
from pathlib import Path

from .adapters.base import ExtractedMessage
from .memory import TranslationMemory
from .translation import load_terminology, validate_translation


def inspect_memory(path: str | Path, terminology_path: str | Path | None = None,
                   output_root: str | Path | None = None) -> tuple[Counter, tuple[str, ...]]:
    memory = TranslationMemory(path)
    terminology = load_terminology(terminology_path) if terminology_path and Path(terminology_path).is_file() else {}
    counts: Counter = Counter()
    issues: list[str] = []
    for entry in memory.entries():
        counts[entry.status] += 1
        if entry.status == "locked" and (not entry.human_confirmed or not entry.translation):
            issues.append(f"{entry.key}: 鎖定譯文缺少人工確認或譯文")
        if entry.translation and entry.status in {"locked", "translated"}:
            problems = validate_translation(
                ExtractedMessage(entry.key, entry.source, entry.source_location, entry.context),
                entry.translation,
                terminology,
            )
            issues.extend(f"{entry.key}: {problem.code}" for problem in problems)
    if output_root is not None:
        issues.extend(inspect_release(output_root))
    return counts, tuple(issues)


def inspect_release(output_root: str | Path) -> tuple[str, ...]:
    root = Path(output_root).resolve()
    pointer_path = root / "current-release.json"
    if not pointer_path.exists():
        return ()
    try:
        pointer = json.loads(pointer_path.read_text(encoding="utf-8"))
        release_id = pointer.get("release_id")
        if not isinstance(release_id, str) or not re.fullmatch(r"r-[0-9a-f]{16}", release_id):
            return ("目前發布指標的版本 ID 無效",)
        releases_root = (root / "releases").resolve()
        release_root = (releases_root / release_id).resolve()
        if not release_root.is_relative_to(releases_root):
            return ("目前發布指標超出版本目錄",)
        manifest = json.loads((release_root / "release-manifest.json").read_text(encoding="utf-8"))
        if manifest.get("release_id") != release_id or manifest.get("locale") != "zh-TW":
            return ("目前發布版本 manifest 不相符",)
        issues: list[str] = []
        for relative in manifest.get("files", []):
            file_path = (release_root / relative).resolve()
            if not file_path.is_relative_to(release_root) or not file_path.is_file():
                issues.append(f"發布檔案不存在或路徑無效：{relative}")
                continue
            try:
                json.loads(file_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                issues.append(f"發布 JSON 格式錯誤：{relative}")
        return tuple(issues)
    except (OSError, json.JSONDecodeError, AttributeError, TypeError) as error:
        return (f"目前發布版本損毀：{error}",)
