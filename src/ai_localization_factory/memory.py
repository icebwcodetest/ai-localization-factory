"""以版本控制友善 JSON 保存的永久翻譯記憶庫。"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Literal

TranslationStatus = Literal["pending", "candidate", "translated", "locked", "stale", "removed"]


def source_fingerprint(source: str) -> str:
    return sha256(source.encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class TranslationEntry:
    key: str
    source: str
    translation: str | None
    source_location: str
    context: str | None
    locale: str
    status: TranslationStatus
    human_confirmed: bool
    updated_at: str
    source_hash: str
    previous_translation: str | None = None

    @classmethod
    def create(
        cls,
        *,
        key: str,
        source: str,
        source_location: str,
        locale: str = "zh-TW",
        context: str | None = None,
        translation: str | None = None,
        status: TranslationStatus = "pending",
        human_confirmed: bool = False,
    ) -> "TranslationEntry":
        if status == "locked" and not human_confirmed:
            raise ValueError("locked 譯文必須標記為人工確認")
        if human_confirmed and status != "locked":
            raise ValueError("人工確認譯文的狀態必須是 locked")
        return cls(key, source, translation, source_location, context, locale, status,
                   human_confirmed, _now(), source_fingerprint(source))


class TranslationMemory:
    """將語系專案內的翻譯記錄原子寫入 JSON，適合提交至獨立語系 Repository。"""

    schema_version = 1

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._entries: dict[str, TranslationEntry] = {}
        if self.path.exists():
            self._load()

    def _load(self) -> None:
        data = json.loads(self.path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schema_version") != self.schema_version:
            raise ValueError("翻譯記憶庫格式版本不支援")
        entries = data.get("entries")
        if not isinstance(entries, dict):
            raise ValueError("翻譯記憶庫缺少 entries 物件")
        loaded: dict[str, TranslationEntry] = {}
        for key, raw in entries.items():
            if not isinstance(raw, dict):
                raise ValueError(f"翻譯記憶項目格式錯誤：{key}")
            entry = TranslationEntry(**raw)
            if entry.key != key or entry.source_hash != source_fingerprint(entry.source):
                raise ValueError(f"翻譯記憶項目鍵或來源指紋不符：{key}")
            if entry.human_confirmed and entry.status not in {"locked", "removed", "stale"}:
                raise ValueError(f"人工確認項目狀態錯誤：{key}")
            loaded[key] = entry
        self._entries = loaded

    def get(self, key: str) -> TranslationEntry | None:
        return self._entries.get(key)

    def entries(self) -> tuple[TranslationEntry, ...]:
        return tuple(self._entries[key] for key in sorted(self._entries))

    def upsert(self, entry: TranslationEntry) -> bool:
        """儲存項目；回傳是否寫入。已鎖定項目只能經明確人工確認更新。"""
        current = self._entries.get(entry.key)
        if current and current.human_confirmed and entry != current:
            return False
        self._entries[entry.key] = entry
        return True

    def update_source(self, *, key: str, source: str, source_location: str,
                      context: str | None = None) -> TranslationEntry:
        current = self._entries.get(key)
        if current is None:
            result = TranslationEntry.create(key=key, source=source,
                                             source_location=source_location, context=context)
        elif current.source == source and current.context == context:
            if current.status == "removed":
                restored_status = "locked" if current.human_confirmed else (
                    "candidate" if current.translation else "pending"
                )
                result = replace(current, status=restored_status,
                                 source_location=source_location, updated_at=_now())
            else:
                result = replace(current, source_location=source_location)
        else:
            # Keep the previous translation for review, but make it unavailable to release.
            result = replace(current, source=source, source_hash=source_fingerprint(source),
                             source_location=source_location, context=context,
                             status="stale", previous_translation=(current.translation or current.previous_translation),
                             updated_at=_now())
        self._entries[key] = result
        return result

    def mark_removed(self, key: str) -> None:
        current = self._entries.get(key)
        if current is not None and current.status != "removed":
            self._entries[key] = replace(current, status="removed", updated_at=_now())

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": self.schema_version,
            "locale": "zh-TW",
            "entries": {key: asdict(self._entries[key]) for key in sorted(self._entries)},
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                             delete=False) as temporary:
                temporary.write(text)
                temporary.flush()
                os.fsync(temporary.fileno())
                temporary_path = Path(temporary.name)
            temporary_path.replace(self.path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()
