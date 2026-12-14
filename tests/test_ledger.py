import json
from nodes import ledger


def test_resolve_dir_empty_uses_output(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger.folder_paths, "get_output_directory", lambda: str(tmp_path))
    assert ledger.resolve_dir("") == tmp_path / "magi2_assets"


def test_resolve_dir_explicit(tmp_path):
    assert ledger.resolve_dir(str(tmp_path / "sync")) == tmp_path / "sync"


def test_read_assets_missing_file_returns_empty(tmp_path):
    assert ledger.read_assets(str(tmp_path)) == []


def test_read_assets_corrupt_file_returns_empty(tmp_path):
    (tmp_path / "assets.json").write_text("{not json", encoding="utf-8")
    assert ledger.read_assets(str(tmp_path)) == []


def test_add_and_read_asset(tmp_path):
    ledger.add_asset(str(tmp_path), {"assetId": "1", "type": "image"})
    ledger.add_asset(str(tmp_path), {"assetId": "2", "type": "video"})
    records = ledger.read_assets(str(tmp_path))
    assert [r["assetId"] for r in records] == ["1", "2"]


def test_remove_asset(tmp_path):
    ledger.add_asset(str(tmp_path), {"assetId": "1"})
    ledger.add_asset(str(tmp_path), {"assetId": "2"})
    ledger.remove_asset(str(tmp_path), "1")
    assert [r["assetId"] for r in ledger.read_assets(str(tmp_path))] == ["2"]


def test_add_task(tmp_path):
    ledger.add_task(str(tmp_path), {"taskId": "9", "status": "succeeded"})
    assert ledger.read_tasks(str(tmp_path))[0]["taskId"] == "9"


def test_write_creates_directory(tmp_path):
    target = tmp_path / "nested" / "dir"
    ledger.add_asset(str(target), {"assetId": "1"})
    assert (target / "assets.json").exists()
