"""語系專案設定的讀取與基本驗證。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse


class ConfigError(ValueError):
    """設定內容不符合專案綱要。"""


@dataclass(frozen=True)
class Upstream:
    repository: str
    ref: str


@dataclass(frozen=True)
class BuildPolicy:
    mode: str
    allow_source_build: bool


@dataclass(frozen=True)
class ProjectConfig:
    schema_version: int
    name: str
    upstream: Upstream
    locale: str
    translation_repository: str
    build_policy: BuildPolicy
    catalog_path: str = "auto"
    translation_provider: str = "none"
    allow_paid_translation: bool = False


def _repository(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{field} 必須是非空字串")
    value = value.strip()
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value):
        return value.rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        raise ConfigError(f"{field} 必須是 owner/name 或 HTTPS GitHub Repository 網址")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2 or any(part in {".", ".."} for part in parts):
        raise ConfigError(f"{field} 必須指向 GitHub Repository 根網址")
    return f"{parts[0]}/{parts[1].removesuffix('.git')}"


def parse_config(data: object) -> ProjectConfig:
    if not isinstance(data, dict):
        raise ConfigError("設定最外層必須是 JSON 物件")
    if data.get("schema_version") != 1:
        raise ConfigError("schema_version 必須是 1")
    name = data.get("name")
    locale = data.get("locale")
    if not isinstance(name, str) or not name.strip():
        raise ConfigError("name 必須是非空字串")
    if locale != "zh-TW":
        raise ConfigError("目前核心版本只接受目標語系 zh-TW")
    upstream_data = data.get("upstream")
    if not isinstance(upstream_data, dict):
        raise ConfigError("upstream 必須是物件")
    ref = upstream_data.get("ref")
    if not isinstance(ref, str) or not ref.strip():
        raise ConfigError("upstream.ref 必須是非空字串")
    policy_data = data.get("build_policy")
    if not isinstance(policy_data, dict):
        raise ConfigError("build_policy 必須是物件")
    mode = policy_data.get("mode")
    allow_source_build = policy_data.get("allow_source_build")
    if mode not in {"localization-only", "adapter-required"}:
        raise ConfigError("build_policy.mode 必須是 localization-only 或 adapter-required")
    if not isinstance(allow_source_build, bool):
        raise ConfigError("build_policy.allow_source_build 必須是布林值")
    if mode == "localization-only" and allow_source_build:
        raise ConfigError("localization-only 模式不得允許來源建置")
    upstream_repository = _repository(upstream_data.get("repository"), "upstream.repository")
    translation_repository = _repository(data.get("translation_repository"), "translation_repository")
    if upstream_repository.casefold() == translation_repository.casefold():
        raise ConfigError("語系 Repository 必須與 App 上游 Repository 分開")
    catalog_path = data.get("catalog_path", "auto")
    if not isinstance(catalog_path, str) or not catalog_path.strip():
        raise ConfigError("catalog_path 必須是 Repository 內的相對路徑")
    catalog = PurePosixPath(catalog_path)
    if catalog.is_absolute() or ".." in catalog.parts:
        raise ConfigError("catalog_path 不可離開上游 Repository")
    translation_data = data.get("translation", {})
    if not isinstance(translation_data, dict):
        raise ConfigError("translation 必須是物件")
    provider = translation_data.get("provider", "none")
    allow_paid = translation_data.get("allow_paid", False)
    if not isinstance(provider, str) or not provider.strip():
        raise ConfigError("translation.provider 必須是非空字串")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]+", provider.strip()):
        raise ConfigError("translation.provider 名稱格式錯誤")
    if not isinstance(allow_paid, bool):
        raise ConfigError("translation.allow_paid 必須是布林值")
    return ProjectConfig(
        schema_version=1,
        name=name.strip(),
        upstream=Upstream(upstream_repository, ref.strip()),
        locale=locale,
        translation_repository=translation_repository,
        build_policy=BuildPolicy(mode, allow_source_build),
        catalog_path=catalog.as_posix(),
        translation_provider=provider.strip(),
        allow_paid_translation=allow_paid,
    )


def load_config(path: str | Path) -> ProjectConfig:
    config_path = Path(path)
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except OSError as error:
        raise ConfigError(f"無法讀取設定檔：{config_path}") from error
    except json.JSONDecodeError as error:
        raise ConfigError(f"JSON 格式錯誤：第 {error.lineno} 行，第 {error.colno} 欄") from error
    return parse_config(data)
