"""以可替換 provider 執行待處理字串的增量翻譯。"""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Mapping

from .adapters.base import ExtractedMessage
from .memory import TranslationMemory
from .translation import TranslationProvider, ValidationIssue, load_terminology, translate_messages


def translate_pending(*, provider: TranslationProvider, memory_path: str | Path,
                      pending_path: str | Path, terminology_path: str | Path | None = None,
                      target_locale: str = "zh-TW") -> tuple[int, tuple[ValidationIssue, ...]]:
    """只送出 pending/stale 且未人工確認的訊息，成功譯文標為 translated。"""
    memory = TranslationMemory(memory_path)
    messages = [ExtractedMessage(entry.key, entry.source, entry.source_location, entry.context)
                for entry in memory.entries()
                if entry.status in {"pending", "stale"} and not entry.human_confirmed]
    if not messages:
        return 0, ()
    terminology: Mapping[str, str] = (
        load_terminology(terminology_path)
        if terminology_path and Path(terminology_path).is_file() else {}
    )
    translated, issues = translate_messages(provider, messages, terminology=terminology,
                                             target_locale=target_locale)
    for key, text in translated.items():
        entry = memory.get(key)
        if entry is None or entry.human_confirmed or entry.status not in {"pending", "stale"}:
            continue
        memory.upsert(replace(entry, translation=text, status="translated",
                              human_confirmed=False))
    if translated:
        memory.save()
        _write_pending_queue(memory, pending_path)
    return len(translated), issues


def _write_pending_queue(memory: TranslationMemory, path: str | Path) -> None:
    unresolved = [asdict(entry) for entry in memory.entries()
                  if entry.status in {"pending", "candidate", "stale"}]
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"schema_version": 1, "locale": "zh-TW",
                                  "entries": unresolved}, ensure_ascii=False, indent=2) + "\n",
                      encoding="utf-8")
