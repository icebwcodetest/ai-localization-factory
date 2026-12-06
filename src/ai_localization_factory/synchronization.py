"""掃描上游既有語系目錄並產生增量待翻譯佇列。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .adapters.base import ExtractedMessage
from .adapters.formats import extract_catalog
from .incremental import MessageDiff, calculate_diff, synchronize_memory
from .memory import TranslationMemory

SUPPORTED_SUFFIXES = {".json", ".arb", ".yaml", ".yml", ".properties", ".po", ".pot",
                      ".xlf", ".xliff", ".resx", ".mo"}
IGNORED_PARTS = {".git", "node_modules", "vendor", "dist", "build", ".venv"}


@dataclass(frozen=True)
class SyncResult:
    diff: MessageDiff
    changed: bool
    queue_size: int


def scan_catalogs(root: str | Path) -> tuple[ExtractedMessage, ...]:
    repository_root = Path(root).resolve()
    messages = []
    for path in sorted(repository_root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        if any(part in IGNORED_PARTS for part in path.relative_to(repository_root).parts):
            continue
        messages.extend(extract_catalog(path, repository_root))
    return tuple(messages)


def synchronize_catalogs(*, source_root: str | Path, memory_path: str | Path,
                         pending_path: str | Path) -> SyncResult:
    messages = scan_catalogs(source_root)
    memory = TranslationMemory(memory_path)
    diff = calculate_diff(messages, memory)
    if diff.is_empty:
        return SyncResult(diff, False, 0)

    synchronize_memory(diff, memory)
    memory.save()
    queue = [asdict(entry) for entry in memory.entries()
             if entry.status in {"pending", "candidate", "stale"}]
    pending = Path(pending_path)
    pending.parent.mkdir(parents=True, exist_ok=True)
    pending.write_text(json.dumps({"schema_version": 1, "locale": "zh-TW",
                                   "entries": queue}, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
    return SyncResult(diff, True, len(queue))
