"""只執行可以由來源與上下文精確證明安全的記憶重用。"""

from __future__ import annotations

from .adapters.base import ExtractedMessage
from .memory import TranslationEntry, TranslationMemory


def suggest_exact_reuse(messages: tuple[ExtractedMessage, ...], memory: TranslationMemory) -> int:
    """將唯一相同原文／上下文的已審核譯文複製為 candidate，不變更人工確認狀態。"""
    candidates: dict[tuple[str, str | None, str], set[str]] = {}
    for entry in memory.entries():
        if entry.status not in {"locked", "translated", "removed"} or not entry.translation:
            continue
        candidates.setdefault((entry.source, entry.context, entry.locale), set()).add(entry.translation)
    reused = 0
    for message in messages:
        current = memory.get(message.key)
        if current is None or current.translation:
            continue
        matches = candidates.get((message.source, message.context, current.locale), set())
        if len(matches) != 1:
            continue
        if memory.upsert(TranslationEntry.create(
            key=message.key, source=message.source, source_location=message.location,
            context=message.context, locale=current.locale, translation=next(iter(matches)),
            status="candidate", human_confirmed=False,
        )):
            reused += 1
    return reused
