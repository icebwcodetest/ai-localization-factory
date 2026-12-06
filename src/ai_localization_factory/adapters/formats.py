"""常見語系格式的唯讀字串擷取器。"""

from __future__ import annotations

import ast
import gettext
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable

from .base import ExtractedMessage


class UnsupportedFormatError(ValueError):
    """格式可辨識，但目前執行環境無法安全解析。"""


def _pointer(parts: tuple[str, ...]) -> str:
    return "/" + "/".join(part.replace("~", "~0").replace("/", "~1") for part in parts)


def _walk_json(value: object, prefix: tuple[str, ...] = ()):
    if isinstance(value, dict):
        for key, child in value.items():
            # ARB metadata describes a neighboring message and is not UI copy.
            if isinstance(key, str) and key.startswith("@"):
                continue
            yield from _walk_json(child, (*prefix, str(key)))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _walk_json(child, (*prefix, str(index)))
    elif isinstance(value, str):
        yield _pointer(prefix), value


def _json(path: Path, root: Path) -> list[ExtractedMessage]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise UnsupportedFormatError(f"JSON 語系檔無法解析：{path}") from error
    return [ExtractedMessage(f"{path.relative_to(root).as_posix()}:{key}", value,
                             f"{path.relative_to(root).as_posix()}:{key}")
            for key, value in _walk_json(data)]


def _yaml(path: Path, root: Path) -> list[ExtractedMessage]:
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError as error:
        raise UnsupportedFormatError("解析 YAML 需要安裝選用依賴 PyYAML") from error
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise UnsupportedFormatError(f"YAML 語系檔無法解析：{path}") from error
    return [ExtractedMessage(f"{path.relative_to(root).as_posix()}:{key}", value,
                             f"{path.relative_to(root).as_posix()}:{key}")
            for key, value in _walk_json(data)]


def _properties(path: Path, root: Path) -> list[ExtractedMessage]:
    messages: list[ExtractedMessage] = []
    logical = ""
    start_line = 0
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not logical:
            start_line = line_number
        logical += line.rstrip()
        if len(logical) % 2 == 1 and logical.endswith("\\"):
            logical = logical[:-1]
            continue
        stripped = logical.lstrip()
        if stripped and not stripped.startswith(("#", "!")):
            match = re.match(r"([^:=\s]+)(?:\s*[:=]|\s+)(.*)$", stripped)
            if match:
                key, value = match.groups()
                messages.append(ExtractedMessage(f"{path.relative_to(root).as_posix()}:{key}",
                                                 _decode_property(value.lstrip()),
                                                 f"{path.relative_to(root).as_posix()}:{start_line}"))
        logical = ""
    return messages


def _decode_property(value: str) -> str:
    # Java properties use \uXXXX escapes. Keep unknown escapes unchanged.
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda match: chr(int(match.group(1), 16)), value)


def _po_string(value: str) -> str:
    try:
        decoded = ast.literal_eval(value)
    except (SyntaxError, ValueError) as error:
        raise UnsupportedFormatError(f"PO 字串格式錯誤：{value}") from error
    if not isinstance(decoded, str):
        raise UnsupportedFormatError(f"PO 字串必須是引號文字：{value}")
    return decoded


def _po(path: Path, root: Path) -> list[ExtractedMessage]:
    lines = path.read_text(encoding="utf-8").splitlines()
    entries: list[dict[str, object]] = []
    entry: dict[str, object] = {}
    field: str | None = None
    start = 1
    for number, line in enumerate([*lines, ""], start=1):
        stripped = line.strip()
        if not stripped:
            if entry:
                entry["line"] = start
                entries.append(entry)
                entry = {}
                field = None
            start = number + 1
            continue
        if stripped.startswith("#"):
            continue
        match = re.match(r"(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?)\s+(.*)$", stripped)
        if match:
            field = match.group(1)
            value = _po_string(match.group(2))
            if field == "msgctxt":
                entry["context"] = value
            elif field == "msgid":
                entry["source"] = value
            elif field == "msgid_plural":
                entry["plural"] = value
            continue
        if stripped.startswith('"') and field:
            value = _po_string(stripped)
            if field in {"msgctxt", "msgid", "msgid_plural"}:
                key = {"msgctxt": "context", "msgid": "source", "msgid_plural": "plural"}[field]
                entry[key] = str(entry.get(key, "")) + value
    messages: list[ExtractedMessage] = []
    for item in entries:
        source = item.get("source")
        if not isinstance(source, str) or not source:
            continue  # Skip the gettext header.
        context = item.get("context")
        identity = (str(context) + "\u0004" if context else "") + source
        key = f"{path.relative_to(root).as_posix()}:{identity}"
        if isinstance(item.get("plural"), str):
            source = f"{source} | {item['plural']}"
        messages.append(ExtractedMessage(key, source, f"{path.relative_to(root).as_posix()}:{item['line']}",
                                         str(context) if context else None))
    return messages


def _xml(path: Path, root: Path, *, resx: bool = False) -> list[ExtractedMessage]:
    try:
        tree = ET.parse(path)
    except (OSError, ET.ParseError) as error:
        raise UnsupportedFormatError(f"XML 語系檔無法解析：{path}") from error
    messages: list[ExtractedMessage] = []
    for element in tree.iter():
        name = element.tag.rsplit("}", 1)[-1]
        if resx and name == "data":
            key = element.attrib.get("name")
            value_element = next((child for child in element if child.tag.rsplit("}", 1)[-1] == "value"), None)
            if key and value_element is not None and value_element.text:
                messages.append(ExtractedMessage(f"{path.relative_to(root).as_posix()}:{key}",
                                                 value_element.text,
                                                 f"{path.relative_to(root).as_posix()}:{key}"))
        elif not resx and name in {"trans-unit", "unit"}:
            identifier = element.attrib.get("id")
            source = next((child for child in element.iter()
                           if child.tag.rsplit("}", 1)[-1] == "source"), None)
            if identifier and source is not None and source.text:
                messages.append(ExtractedMessage(f"{path.relative_to(root).as_posix()}:{identifier}",
                                                 source.text,
                                                 f"{path.relative_to(root).as_posix()}:{identifier}"))
    return messages


def _mo(path: Path, root: Path) -> list[ExtractedMessage]:
    try:
        with path.open("rb") as file:
            catalog = gettext.GNUTranslations(file)
    except (OSError, EOFError, ValueError, LookupError) as error:
        raise UnsupportedFormatError(f"MO 檔無法解析：{path}") from error
    messages: list[ExtractedMessage] = []
    for source in catalog._catalog:
        if not isinstance(source, str) or not source:
            continue
        messages.append(ExtractedMessage(f"{path.relative_to(root).as_posix()}:{source}", source,
                                         f"{path.relative_to(root).as_posix()}:{source}"))
    return messages


_EXTRACTORS: dict[str, Callable[[Path, Path], list[ExtractedMessage]]] = {
    ".json": _json,
    ".arb": _json,
    ".yaml": _yaml,
    ".yml": _yaml,
    ".properties": _properties,
    ".po": _po,
    ".pot": _po,
    ".xlf": lambda path, root: _xml(path, root),
    ".xliff": lambda path, root: _xml(path, root),
    ".resx": lambda path, root: _xml(path, root, resx=True),
    ".mo": _mo,
}


def extract_catalog(path: str | Path, repository_root: str | Path) -> tuple[ExtractedMessage, ...]:
    """依副檔名讀取單一語系目錄檔；不改寫來源檔。"""
    root = Path(repository_root).resolve()
    catalog_path = Path(path).resolve()
    if not catalog_path.is_relative_to(root):
        raise ValueError("語系檔必須位於指定的 Repository 目錄內")
    extractor = _EXTRACTORS.get(catalog_path.suffix.lower())
    if extractor is None:
        raise UnsupportedFormatError(f"不支援的語系格式：{catalog_path.suffix}")
    return tuple(extractor(catalog_path, root))
