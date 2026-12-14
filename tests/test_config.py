import json
import pytest
from nodes import config


def _write(tmp_path, monkeypatch, entries):
    p = tmp_path / "api_keys.json"
    p.write_text(json.dumps(entries), encoding="utf-8")
    monkeypatch.setattr(config, "API_KEYS_PATH", p)
    return p


def test_load_api_keys_missing_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_KEYS_PATH", tmp_path / "nope.json")
    with pytest.raises(config.ConfigError) as exc:
        config.load_api_keys()
    assert "api_keys.json" in str(exc.value)


def test_load_api_keys_malformed(tmp_path, monkeypatch):
    p = tmp_path / "api_keys.json"
    p.write_text("{not json", encoding="utf-8")
    monkeypatch.setattr(config, "API_KEYS_PATH", p)
    with pytest.raises(config.ConfigError):
        config.load_api_keys()


def test_list_api_key_names(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, [{"customName": "A", "apiKey": "k1"}])
    assert config.list_api_key_names() == ["A"]


def test_list_api_key_names_missing_file_returns_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "API_KEYS_PATH", tmp_path / "nope.json")
    assert config.list_api_key_names() == []


def test_get_api_key(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, [{"customName": "A", "apiKey": "k1"}])
    assert config.get_api_key("A") == "k1"


def test_get_api_key_unknown_name(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, [{"customName": "A", "apiKey": "k1"}])
    with pytest.raises(config.ConfigError) as exc:
        config.get_api_key("B")
    assert "B" in str(exc.value)


def test_get_api_key_missing_key(tmp_path, monkeypatch):
    _write(tmp_path, monkeypatch, [{"customName": "A"}])
    with pytest.raises(config.ConfigError) as exc:
        config.get_api_key("A")
    assert "apiKey" in str(exc.value)
