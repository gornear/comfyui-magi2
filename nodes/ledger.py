"""Local ledger for uploaded assets and successful tasks.

The Sand AI API has no list endpoint for either assets or tasks, so the only
way to offer a visible asset manager and task history is to record them
locally. The ledger lives in a directory that defaults to
``<ComfyUI output>/magi2_assets/`` and can be pointed at a synced folder so
another machine sees the same records.

Writes are atomic: the new content goes to a temp file in the same directory
and is then renamed onto the target, so a crash cannot leave a half-written
ledger.
"""

import json
import logging
import os
from pathlib import Path

import folder_paths

from .constants import DEFAULT_LEDGER_DIRNAME

LOGGER = logging.getLogger("magi2")

ASSETS_FILENAME = "assets.json"
TASKS_FILENAME = "tasks.json"


def resolve_dir(storage_dir: str) -> Path:
    """Return the ledger directory. An empty value means the default."""
    if storage_dir and storage_dir.strip():
        return Path(storage_dir.strip())
    return Path(folder_paths.get_output_directory()) / DEFAULT_LEDGER_DIRNAME


def _read(path: Path) -> list[dict]:
    """Return the records in ``path``, or an empty list when unreadable."""
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        LOGGER.warning("[Magi2] could not read %s: %s", path, exc)
        return []
    if not isinstance(raw, list):
        LOGGER.warning("[Magi2] %s is not a JSON array; ignoring it", path)
        return []
    return [entry for entry in raw if isinstance(entry, dict)]


def _write(path: Path, records: list[dict]) -> None:
    """Write ``records`` to ``path`` atomically, creating the directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def read_assets(storage_dir: str) -> list[dict]:
    return _read(resolve_dir(storage_dir) / ASSETS_FILENAME)


def write_assets(storage_dir: str, records: list[dict]) -> None:
    _write(resolve_dir(storage_dir) / ASSETS_FILENAME, records)


def add_asset(storage_dir: str, record: dict) -> None:
    records = read_assets(storage_dir)
    records.append(record)
    write_assets(storage_dir, records)


def remove_asset(storage_dir: str, asset_id: str) -> None:
    records = [r for r in read_assets(storage_dir) if str(r.get("assetId")) != str(asset_id)]
    write_assets(storage_dir, records)


def read_tasks(storage_dir: str) -> list[dict]:
    return _read(resolve_dir(storage_dir) / TASKS_FILENAME)


def add_task(storage_dir: str, record: dict) -> None:
    records = read_tasks(storage_dir)
    records.append(record)
    _write(resolve_dir(storage_dir) / TASKS_FILENAME, records)


def update_task(storage_dir: str, task_id: str, changes: dict) -> dict | None:
    """Merge ``changes`` into the task with ``task_id`` and return it."""
    records = read_tasks(storage_dir)
    updated = None
    for record in records:
        if str(record.get("taskId")) == str(task_id):
            record.update(changes)
            updated = record
            break
    if updated is not None:
        _write(resolve_dir(storage_dir) / TASKS_FILENAME, records)
    return updated
