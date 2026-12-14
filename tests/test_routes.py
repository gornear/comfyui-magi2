import asyncio
import time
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


def test_url_is_fresh_within_60_minutes():
    now = 1_000_000.0
    record = {"url": "https://x/1.png", "urlFetchedAt": now - 59 * 60}
    assert routes._url_is_fresh(record, now) is True


def test_url_is_stale_at_60_minutes():
    now = 1_000_000.0
    record = {"url": "https://x/1.png", "urlFetchedAt": now - 60 * 60}
    assert routes._url_is_fresh(record, now) is False


def test_url_is_stale_without_fetch_time():
    assert routes._url_is_fresh({"url": "https://x/1.png"}, 1_000_000.0) is False


def test_sweep_skips_fresh_urls(monkeypatch):
    """A fresh URL must not be re-fetched; only stale ones are."""
    calls = []

    async def fake_get_asset(api_key, asset_id):
        calls.append(asset_id)
        return {"id": asset_id, "url": f"https://x/{asset_id}.png"}

    monkeypatch.setattr(routes.client, "get_asset", fake_get_asset)
    now = time.time()
    records = [
        {"assetId": "1", "url": "https://x/1.png", "urlFetchedAt": now},
        {"assetId": "2", "url": "https://x/2.png", "urlFetchedAt": now - 61 * 60},
    ]
    result = asyncio.run(routes._sweep_assets("k", records))
    assert calls == ["2"]
    by_id = {r["assetId"]: r for r in result}
    assert by_id["1"]["url"] == "https://x/1.png"
    assert by_id["2"]["url"] == "https://x/2.png"


def test_rate_limiter_allows_20_then_waits(monkeypatch):
    """The 21st call within the window must wait for the oldest to expire."""
    limiter = routes.RateLimiter(max_calls=20, window=60.0)
    slept = []
    clock = {"t": 0.0}

    async def fake_sleep(seconds):
        slept.append(seconds)
        clock["t"] += seconds

    monkeypatch.setattr(routes.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(routes.time, "monotonic", lambda: clock["t"])

    async def run():
        for _ in range(21):
            await limiter.acquire()

    asyncio.run(run())
    assert len(slept) == 1
    assert slept[0] > 0


def test_existing_filenames_returns_recorded_names(tmp_path):
    from nodes import ledger

    ledger.add_asset(str(tmp_path), {"assetId": "1", "filename": "a.png"})
    ledger.add_asset(str(tmp_path), {"assetId": "2", "filename": "b.mp4"})
    assert routes._existing_filenames(str(tmp_path)) == {"a.png", "b.mp4"}


def test_refresh_task_updates_record_on_success(monkeypatch, tmp_path):
    from nodes import ledger

    ledger.add_task(str(tmp_path), {"taskId": "9", "status": "succeeded", "seed": -1})

    async def fake_get_generation(api_key, task_id):
        return {
            "id": task_id,
            "status": "succeeded",
            "output": {"videoUrl": "https://x/9.mp4", "seed": 42, "resolution": "1080p"},
            "createdAt": "2026-12-14T10:30:00.000Z",
        }

    monkeypatch.setattr(routes.client, "get_generation", fake_get_generation)
    result = asyncio.run(routes._refresh_task("k", str(tmp_path), "9"))
    assert result["videoUrl"] == "https://x/9.mp4"
    assert result["seed"] == 42
    assert result["expired"] is False
    stored = ledger.read_tasks(str(tmp_path))[0]
    assert stored["seed"] == 42
    assert stored["videoUrl"] == "https://x/9.mp4"


def test_refresh_task_marks_expired_on_404(monkeypatch, tmp_path):
    from nodes import ledger

    ledger.add_task(str(tmp_path), {"taskId": "9", "status": "succeeded"})

    async def fake_get_generation(api_key, task_id):
        raise routes.client.Magi2Error("generation_not_found", "gone", 404)

    monkeypatch.setattr(routes.client, "get_generation", fake_get_generation)
    result = asyncio.run(routes._refresh_task("k", str(tmp_path), "9"))
    assert result["expired"] is True
    stored = ledger.read_tasks(str(tmp_path))[0]
    assert stored["expired"] is True
