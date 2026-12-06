"""可替換的翻譯供應者介面與不呼叫外部服務的品質檢查。"""

from __future__ import annotations

import re
import json
import importlib
from importlib.metadata import entry_points
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Protocol, Sequence

from .adapters.base import ExtractedMessage


class TranslationProvider(Protocol):
    name: str

    def translate(self, messages: Sequence[ExtractedMessage], *, target_locale: str,
                  terminology: Mapping[str, str]) -> Mapping[str, str]:
        """只翻譯呼叫端提供的差異項目；供應者須自行揭露計費與隱私條款。"""


def load_provider(name: str) -> TranslationProvider:
    """從可選套件 Entry Point 載入翻譯服務；核心不預設任何外部或付費服務。"""
    if ":" in name:
        module_name, separator, factory_name = name.partition(":")
        if (not separator or not re.fullmatch(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*", module_name)
                or not re.fullmatch(r"[A-Za-z_]\w*", factory_name)):
            raise ValueError("provider 匯入路徑格式錯誤，應為 package.module:Provider")
        factory = getattr(importlib.import_module(module_name), factory_name)
        provider = factory()
        if not callable(getattr(provider, "translate", None)):
            raise TypeError(f"翻譯供應者缺少 translate()：{name}")
        return provider
    matches = [point for point in entry_points(group="ai_localization_factory.providers")
               if point.name == name]
    if not matches:
        raise ValueError(f"找不到翻譯供應者外掛：{name}")
    if len(matches) > 1:
        raise ValueError(f"翻譯供應者名稱重複：{name}")
    provider = matches[0].load()()
    if not callable(getattr(provider, "translate", None)):
        raise TypeError(f"翻譯供應者缺少 translate()：{name}")
    return provider


_PLACEHOLDER = re.compile(
    r"\{\{?\s*[\w.-]+\s*\}?\}|%\([\w.-]+\)[#0 +\-]?[\d.*]*[a-zA-Z]|"
    r"%[#0 +\-]?[\d.*]*[a-zA-Z]|\$\{[^}]+\}"
)


@dataclass(frozen=True)
class ValidationIssue:
    key: str
    code: str
    detail: str


def load_terminology(path: str | Path) -> Mapping[str, str]:
    """讀取由繁中專案保存的來源詞彙到臺灣繁中用詞對照表。"""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    terms = data.get("terms") if isinstance(data, dict) else None
    if not isinstance(terms, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                          for k, v in terms.items()):
        raise ValueError("術語表必須包含字串鍵值的 terms 物件")
    return terms


def validate_translation(message: ExtractedMessage, translation: str,
                         terminology: Mapping[str, str] | None = None) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []
    if not translation.strip():
        issues.append(ValidationIssue(message.key, "empty", "譯文不可為空"))
    source_tokens = sorted(_PLACEHOLDER.findall(message.source))
    target_tokens = sorted(_PLACEHOLDER.findall(translation))
    if source_tokens != target_tokens:
        issues.append(ValidationIssue(message.key, "placeholder-mismatch",
                                      f"佔位符不同：來源 {source_tokens}；譯文 {target_tokens}"))
    for source_term, preferred in (terminology or {}).items():
        if source_term.casefold() in message.source.casefold() and preferred not in translation:
            issues.append(ValidationIssue(message.key, "terminology-mismatch",
                                          f"來源含「{source_term}」，譯文應使用「{preferred}」"))
    return tuple(issues)


def validate_batch(messages: Sequence[ExtractedMessage], translations: Mapping[str, str],
                   terminology: Mapping[str, str] | None = None) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []
    for message in messages:
        translation = translations.get(message.key)
        if translation is None:
            issues.append(ValidationIssue(message.key, "missing", "缺少對應譯文"))
        else:
            issues.extend(validate_translation(message, translation, terminology))
    unexpected = set(translations) - {message.key for message in messages}
    issues.extend(ValidationIssue(key, "unexpected", "供應者回傳未要求的鍵") for key in sorted(unexpected))
    return tuple(issues)


def translate_messages(provider: TranslationProvider, messages: Sequence[ExtractedMessage], *,
                       terminology: Mapping[str, str], target_locale: str = "zh-TW") -> tuple[dict[str, str], tuple[ValidationIssue, ...]]:
    """執行單批增量翻譯並驗證結果；不自行呼叫或選擇供應者。"""
    if not messages:
        return {}, ()
    results = provider.translate(messages, target_locale=target_locale, terminology=terminology)
    issues = validate_batch(messages, results, terminology)
    invalid_keys = {issue.key for issue in issues if issue.code != "unexpected"}
    return ({key: value for key, value in results.items() if key not in invalid_keys}, issues)
