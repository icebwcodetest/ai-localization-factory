"""只產生翻譯覆蓋層，不建置或重新封裝 App。"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .adapters.formats import UnsupportedFormatError
from .memory import TranslationMemory, source_fingerprint
from .translation import validate_translation
from .translation import load_terminology
from .adapters.base import ExtractedMessage


class ReleaseError(ValueError):
    """語系覆蓋層無法安全發布。"""


def _set_pointer(tree: Any, pointer: str, value: str) -> None:
    if not pointer.startswith("/"):
        raise ReleaseError(f"JSON Pointer 格式錯誤：{pointer}")
    parts = [part.replace("~1", "/").replace("~0", "~") for part in pointer[1:].split("/")]
    node = tree
    for token in parts[:-1]:
        try:
            node = node[int(token)] if isinstance(node, list) else node[token]
        except (KeyError, IndexError, ValueError, TypeError) as error:
            raise ReleaseError(f"來源目錄不含翻譯鍵路徑：{pointer}") from error
    token = parts[-1]
    try:
        if isinstance(node, list):
            node[int(token)] = value
        else:
            node[token] = value
    except (KeyError, IndexError, ValueError, TypeError) as error:
        raise ReleaseError(f"來源目錄不含翻譯鍵路徑：{pointer}") from error


def _get_pointer(tree: Any, pointer: str) -> Any:
    if not pointer.startswith("/"):
        raise ReleaseError(f"JSON Pointer 格式錯誤：{pointer}")
    node = tree
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        try:
            node = node[int(token)] if isinstance(node, list) else node[token]
        except (KeyError, IndexError, ValueError, TypeError) as error:
            raise ReleaseError(f"來源目錄不含翻譯鍵路徑：{pointer}") from error
    return node


def publish_json_overlays(*, source_root: str | Path, memory_path: str | Path,
                          output_root: str | Path,
                          terminology_path: str | Path | None = None) -> dict[str, str]:
    source = Path(source_root).resolve()
    output = Path(output_root).resolve()
    memory = TranslationMemory(memory_path)
    terminology = load_terminology(terminology_path) if terminology_path and Path(terminology_path).is_file() else {}
    grouped: dict[str, list] = {}
    for entry in memory.entries():
        if entry.status not in {"locked", "translated"} or not entry.translation:
            continue
        if entry.source_hash != source_fingerprint(entry.source):
            raise ReleaseError(f"翻譯來源指紋不符：{entry.key}")
        relative, separator, pointer = entry.key.partition(":")
        if not separator or Path(relative).suffix.lower() not in {".json", ".arb"}:
            raise UnsupportedFormatError(f"目前發布器只處理 JSON／ARB：{entry.key}")
        validation = validate_translation(ExtractedMessage(entry.key, entry.source, entry.source_location,
                                                            entry.context), entry.translation, terminology)
        if validation:
            raise ReleaseError(f"譯文驗證失敗：{entry.key}（{validation[0].code}）")
        grouped.setdefault(relative, []).append((pointer, entry.translation, entry))
    if not grouped:
        raise ReleaseError("沒有可發布的 locked 或 translated 譯文")

    staged: dict[str, bytes] = {}
    for relative, entries in grouped.items():
        source_file = (source / relative).resolve()
        if not source_file.is_relative_to(source) or not source_file.is_file():
            raise ReleaseError(f"找不到上游來源語系檔：{relative}")
        try:
            tree = copy.deepcopy(json.loads(source_file.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as error:
            raise ReleaseError(f"上游 JSON 語系檔無法解析：{relative}") from error
        for pointer, translation, entry in entries:
            if _get_pointer(tree, pointer) != entry.source:
                raise ReleaseError(f"上游原文已變更，拒絕覆蓋舊譯文：{entry.key}")
            _set_pointer(tree, pointer, translation)
        target = Path("locales") / "zh-TW" / relative
        staged[target.as_posix()] = (json.dumps(tree, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    digest = hashlib.sha256()
    for path, content in sorted(staged.items()):
        digest.update(path.encode("utf-8"))
        digest.update(content)
    release_id = "r-" + digest.hexdigest()[:16]
    releases = output / "releases"
    release_dir = releases / release_id
    releases.mkdir(parents=True, exist_ok=True)
    if not release_dir.exists():
        with tempfile.TemporaryDirectory(prefix=".release-", dir=releases) as temporary:
            stage = Path(temporary)
            for relative, content in staged.items():
                target = stage / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            manifest = {"release_id": release_id, "locale": "zh-TW",
                        "files": sorted(staged), "source_count": sum(len(items) for items in grouped.values())}
            (stage / "release-manifest.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            stage.rename(release_dir)
    pointer_file = output / "current-release.json"
    previous: list[str] = []
    if pointer_file.is_file():
        old = json.loads(pointer_file.read_text(encoding="utf-8"))
        if old.get("release_id") == release_id:
            return {"release_id": release_id, "path": str(release_dir), "files": str(len(staged))}
        previous = [old["release_id"], *old.get("previous", [])]
    pointer = {"release_id": release_id, "previous": list(dict.fromkeys(previous))[:20]}
    _atomic_json(pointer_file, pointer)
    return {"release_id": release_id, "path": str(release_dir), "files": str(len(staged))}


def rollback_release(*, output_root: str | Path, release_id: str | None = None) -> str:
    output = Path(output_root).resolve()
    pointer_file = output / "current-release.json"
    if not pointer_file.is_file():
        raise ReleaseError("找不到目前的語系發布記錄")
    pointer = json.loads(pointer_file.read_text(encoding="utf-8"))
    target = release_id or (pointer.get("previous") or [None])[0]
    if not target or not (output / "releases" / target / "release-manifest.json").is_file():
        raise ReleaseError(f"找不到可回滾的語系版本：{target}")
    previous = [pointer["release_id"], *[item for item in pointer.get("previous", []) if item != target]]
    _atomic_json(pointer_file, {"release_id": target, "previous": previous[:20]})
    return target


def _atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temporary:
            json.dump(value, temporary, ensure_ascii=False, indent=2)
            temporary.write("\n")
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary_path = Path(temporary.name)
        temporary_path.replace(path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()
