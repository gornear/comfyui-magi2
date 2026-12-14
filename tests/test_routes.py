import asyncio
from nodes import routes


def test_register_routes_is_callable():
    assert callable(routes.register_routes)


def test_config_payload_has_no_secrets(monkeypatch):
    monkeypatch.setattr(routes.config, "list_api_key_names", lambda: ["A"])
    payload = routes._config_payload()
    assert payload == {"names": ["A"]}
    assert "apiKey" not in str(payload)


def test_sweep_marks_missing_assets(monkeypatch):
    async def fake_get_asset(api_key, asset_id):
        if asset_id == "1":
            return {"id": 1, "url": "https://x/1.png"}
        raise routes.client.Magi2Error("asset_not_found", "gone", 404)

    monkeypatch.setattr(routes.client, "get_asset", fake_get_asset)
    records = [{"assetId": "1"}, {"assetId": "2"}]
    result = asyncio.run(routes._sweep_assets("k", records))
    by_id = {r["assetId"]: r for r in result}
    assert by_id["1"]["missing"] is False
    assert by_id["1"]["url"] == "https://x/1.png"
    assert by_id["2"]["missing"] is True
