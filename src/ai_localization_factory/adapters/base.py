"""App Adapter 的最小介面；具體框架支援會分階段加入。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence


@dataclass(frozen=True)
class ExtractedMessage:
    key: str
    source: str
    location: str
    context: str | None = None


@dataclass(frozen=True)
class ChangeSet:
    added: tuple[ExtractedMessage, ...] = ()
    changed: tuple[ExtractedMessage, ...] = ()
    removed_keys: tuple[str, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not (self.added or self.changed or self.removed_keys)


class AppAdapter(Protocol):
    """Adapter 僅讀取必要來源檔，並輸出穩定訊息鍵與來源位置。"""

    name: str

    def detect(self, repository_root: Path) -> bool:
        """判斷此 Adapter 是否適用於指定來源。"""

    def extract(self, repository_root: Path) -> Sequence[ExtractedMessage]:
        """提取使用者可見字串，不修改 App 原始碼。"""

    def apply(self, catalog: Path, repository_root: Path) -> tuple[Path, ...]:
        """只套用語系檔或覆蓋層，回報實際變更檔案。"""
