"""每月整理永久翻譯記憶與待處理佇列，不刪除任何翻譯紀錄。"""

from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
import tempfile

from .memory import TranslationMemory


def compact_translation_data(*, memory_path: str | Path,
                             pending_path: str | Path) -> dict[str, object]:
    """正規化記憶 JSON，從記憶庫重建佇列；已確認、封存及舊譯文全部保留。"""
    memory = TranslationMemory(memory_path)
    entries = memory.entries()
    memory_file = Path(memory_path)
    memory_before = memory_file.read_bytes() if memory_file.exists() else None
    memory.save()

    pending_entries = [asdict(entry) for entry in entries
                       if entry.status in {"pending", "candidate", "stale"}]
    pending_payload = {"schema_version": 1, "locale": "zh-TW", "entries": pending_entries}
    pending_text = json.dumps(pending_payload, ensure_ascii=False, indent=2) + "\n"
    pending_file = Path(pending_path)
    pending_before = pending_file.read_bytes() if pending_file.exists() else None
    _atomic_write(pending_file, pending_text.encode("utf-8"))

    changed_files = []
    if memory_before != memory_file.read_bytes():
        changed_files.append(str(memory_file))
    if pending_before != pending_file.read_bytes():
        changed_files.append(str(pending_file))
    return {"entries": len(entries), "pending": len(pending_entries),
            "changed_files": changed_files}


def _atomic_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as temporary:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        temporary_path.replace(path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
