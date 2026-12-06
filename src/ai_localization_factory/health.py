"""翻譯記憶健康檢查。"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .adapters.base import ExtractedMessage
from .memory import TranslationMemory
from .translation import load_terminology, validate_translation


def inspect_memory(path: str | Path, terminology_path: str | Path | None = None) -> tuple[Counter, tuple[str, ...]]:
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
    return counts, tuple(issues)
