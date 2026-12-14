"""Credential loading for magi2.

Credentials live in ``api_keys.json`` next to the package root, an array of
entries. Each entry carries a display name and the Sand AI API key. The file is
git-ignored. Nodes only ever expose the ``customName`` of an entry, never the
secret itself, because widget values are stored in the workflow JSON.
"""

import json
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent
API_KEYS_PATH = PACKAGE_ROOT / "api_keys.json"


class ConfigError(Exception):
    """Raised when a credential file is missing, malformed, or incomplete."""


def load_api_keys() -> list[dict]:
    """Return every entry of ``api_keys.json``."""
    if not API_KEYS_PATH.exists():
        raise ConfigError(
            f"Credential file '{API_KEYS_PATH.name}' was not found at {API_KEYS_PATH}. "
            f"Copy 'api_keys.json.example' to 'api_keys.json' and fill in your credentials."
        )
    try:
        raw = json.loads(API_KEYS_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"Credential file '{API_KEYS_PATH.name}' is not valid JSON: {exc}") from exc
    if not isinstance(raw, list):
        raise ConfigError(
            f"Credential file '{API_KEYS_PATH.name}' must contain a JSON array of entries."
        )
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict):
            raise ConfigError(
                f"Credential file '{API_KEYS_PATH.name}' entry {index} must be a JSON object."
            )
    return raw


def _names(entries: list[dict]) -> list[str]:
    return [str(entry.get("customName", "")) for entry in entries if entry.get("customName")]


def list_api_key_names() -> list[str]:
    """Return the available API key names, or an empty list when unconfigured.

    Node registration calls this at import time, so a missing file must not
    raise here.
    """
    try:
        return _names(load_api_keys())
    except ConfigError:
        return []


def get_api_key(custom_name: str) -> str:
    """Return the API key stored under ``custom_name``."""
    entries = load_api_keys()
    for entry in entries:
        if entry.get("customName") == custom_name:
            if not entry.get("apiKey"):
                raise ConfigError(
                    f"Entry '{custom_name}' in 'api_keys.json' is missing: apiKey."
                )
            return str(entry["apiKey"])
    available = ", ".join(_names(entries)) or "<none>"
    raise ConfigError(
        f"API key '{custom_name}' was not found in 'api_keys.json'. "
        f"Available names: {available}."
    )
