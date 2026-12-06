"""持久化每個語系專案的同步、測試、發布與工作進度。"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from typing import Any


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def initialize_records(root: str | Path, *, upstream: str, ref: str,
                       translation_repository: str, name: str,
                       catalog_path: str = "auto") -> None:
    """建立新語系專案必備的可版本控制工作紀錄。"""
    directory = Path(root)
    timestamp = now_utc()
    _write_json(directory / "SYNC_STATUS.json", {
        "schema_version": 1, "state": "尚未同步", "upstream": upstream, "ref": ref,
        "last_checked_at": None, "last_successful_sync_at": None,
        "last_result": None, "updated_at": timestamp,
    })
    _write_json(directory / "TEST_REPORT.json", {
        "schema_version": 1, "state": "尚未測試", "checked_at": None, "checks": [],
    })
    (directory / "TEST_REPORT.md").write_text(
        "# 語系驗證報告\n\n尚未執行健康檢查。\n", encoding="utf-8")
    _write_json(directory / "RELEASE_HISTORY.json", {
        "schema_version": 1, "locale": "zh-TW", "releases": [],
    })
    _write_json(directory / "TASK_STATE.json", {
        "schema_version": 1, "phase": "專案初始化", "state": "就緒",
        "updated_at": timestamp, "last_task": None, "history": [],
    })
    (directory / "CHANGELOG.md").write_text(
        "# 語系維護紀錄\n\n尚未執行上游同步。後續只記錄新增、修改或移除的來源字串。\n",
        encoding="utf-8",
    )
    (directory / "APP_CONFIG.yaml").write_text(
        "# 語系專案設定；project.json 是命令列及 Actions 使用的同值機器設定。\n"
        f"schema_version: 1\napp_name: {_yaml(name)}\n"
        f"upstream_repository: {_yaml(upstream)}\nupstream_ref: {_yaml(ref)}\n"
        "target_locale: zh-TW\n"
        f"translation_repository: {_yaml(translation_repository)}\n"
        f"catalog_path: {_yaml(catalog_path)}\nbuild_policy: localization-only\n"
        "allow_source_build: false\ntranslation_provider: none\nallow_paid_translation: false\n"
        "translation_memory: localization/translation-memory.json\n"
        "terminology: localization/術語表.json\n",
        encoding="utf-8",
    )


def record_task(root: str | Path, *, task: str, state: str,
                details: dict[str, Any] | None = None) -> None:
    path = Path(root) / "TASK_STATE.json"
    data = _read_json(path, {"schema_version": 1, "history": []})
    timestamp = now_utc()
    item = {"task": task, "state": state, "updated_at": timestamp,
            "details": details or {}}
    history = data.get("history", [])
    if not isinstance(history, list):
        history = []
    previous = data.get("last_task")
    if (isinstance(previous, dict) and previous.get("task") == task
            and previous.get("state") == state
            and previous.get("details", {}) == (details or {})):
        return
    data.update({"phase": task, "state": state, "updated_at": timestamp,
                 "last_task": item, "history": [*history[-49:], item]})
    _write_json(path, data)


def record_sync(root: str | Path, *, source_root: str, added: int, changed: int,
                removed: int, queue_size: int, no_changes: bool) -> None:
    directory = Path(root)
    counts = {"added": added, "changed": changed, "removed": removed,
              "pending": queue_size}
    status_path = directory / "SYNC_STATUS.json"
    status = _read_json(status_path, {"schema_version": 1})
    if (no_changes and status.get("state") == "無差異"
            and status.get("source_root") == source_root
            and status.get("last_result") == counts):
        return
    timestamp = now_utc()
    status.update({"state": "無差異" if no_changes else "同步完成",
                   "source_root": source_root, "last_checked_at": timestamp,
                   "last_successful_sync_at": timestamp, "last_result": counts,
                   "updated_at": timestamp})
    _write_json(status_path, status)
    record_task(directory, task="上游增量同步", state="無差異" if no_changes else "完成",
                details={"source_root": source_root, **counts})
    if not no_changes:
        changelog = directory / "CHANGELOG.md"
        with changelog.open("a", encoding="utf-8") as output:
            output.write(f"\n## {timestamp}\n\n"
                         f"上游字串變更：新增 {added}、修改 {changed}、移除 {removed}；"
                         f"待翻譯 {queue_size} 筆。\n")


def record_failure(root: str | Path, *, task: str, error: str) -> None:
    if task == "翻譯記憶與發布健康檢查":
        record_test(root, task=task, passed=False, checks=[], issues=[error])
    else:
        record_task(root, task=task, state="失敗", details={"error": error})
    if task == "上游增量同步":
        path = Path(root) / "SYNC_STATUS.json"
        data = _read_json(path, {"schema_version": 1})
        data.update({"state": "同步失敗", "last_checked_at": now_utc(),
                     "last_error": error, "updated_at": now_utc()})
        _write_json(path, data)


def record_test(root: str | Path, *, task: str, passed: bool,
                checks: list[str], issues: list[str] | tuple[str, ...] = ()) -> None:
    directory = Path(root)
    timestamp = now_utc()
    state = "通過" if passed else "失敗"
    _write_json(directory / "TEST_REPORT.json", {
        "schema_version": 1, "state": state, "task": task,
        "checked_at": timestamp, "checks": checks, "issues": list(issues),
    })
    lines = ["# 語系驗證報告", "", f"- 執行時間：{timestamp}",
             f"- 工作：{task}", f"- 結果：{state}", "", "## 檢查項目", ""]
    lines.extend(f"- {'通過' if passed else '檢查'}：{check}" for check in checks)
    if issues:
        lines.extend(["", "## 問題", "", *(f"- {issue}" for issue in issues)])
    (directory / "TEST_REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    record_task(directory, task=task, state=state,
                details={"checks": checks, "issues": list(issues)})


def record_release(root: str | Path, *, release_id: str, files: int,
                   action: str = "publish") -> bool:
    directory = Path(root)
    path = directory / "RELEASE_HISTORY.json"
    data = _read_json(path, {"schema_version": 1, "locale": "zh-TW", "releases": []})
    releases = data.get("releases", [])
    if any(isinstance(entry, dict) and entry.get("release_id") == release_id
           and entry.get("files") == files and entry.get("action") == action
           for entry in releases):
        record_task(directory, task="語系發布" if action == "publish" else "語系回滾",
                    state="無變更", details={"release_id": release_id, "files": files})
        return False
    item = {"release_id": release_id, "files": files, "action": action,
            "updated_at": now_utc()}
    data["releases"] = [entry for entry in releases if entry.get("release_id") != release_id]
    data["releases"].append(item)
    data["releases"] = data["releases"][-100:]
    _write_json(path, data)
    with (directory / "CHANGELOG.md").open("a", encoding="utf-8") as output:
        output.write(f"\n## {item['updated_at']}\n\n"
                     f"語系版本 {action}：`{release_id}`，更新 {files} 個檔案。\n")
    record_task(directory, task="語系發布" if action == "publish" else "語系回滾",
                state="完成", details=item)
    return True


def _read_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.is_file():
        return dict(default)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"工作紀錄格式錯誤：{path}")
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent,
                                         delete=False) as output:
            json.dump(data, output, ensure_ascii=False, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
            temporary_path = Path(output.name)
        temporary_path.replace(path)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()


def _yaml(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)
