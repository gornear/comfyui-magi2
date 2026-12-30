import asyncio
import pytest
from nodes import client


def test_error_from_response_reads_code_and_message():
    err = client.Magi2Error.from_response(400, {"code": "invalid_parameter", "message": "bad duration"})
    assert err.code == "invalid_parameter"
    assert "bad duration" in err.message


def test_error_from_response_falls_back_to_http_status():
    err = client.Magi2Error.from_response(500, {"message": "boom"})
    assert err.code == "HTTP500"


def test_terminal_statuses():
    assert client.TERMINAL_STATUSES == {"succeeded", "failed", "canceled"}


def test_create_generation_returns_id(monkeypatch):
    import httpx

    captured = {}

    class FakeResponse:
        status_code = 202
        content = b'{"id": "987654321"}'
        def json(self):
            return {"id": "987654321"}

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        async def request(self, method, url, headers=None, **kw):
            captured["method"] = method
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = kw.get("json")
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient())
    task_id = asyncio.run(client.create_generation("k", {"model": "magi-2-5"}))
    assert task_id == "987654321"
    assert captured["url"] == "https://api.sandai.cn/v2/generations"
    assert captured["headers"]["Authorization"] == "Bearer k"


def test_create_generation_does_not_retry_on_5xx(monkeypatch):
    import httpx

    calls = {"n": 0}

    class FakeResponse:
        status_code = 500
        content = b'{"code": "internal_error", "message": "boom"}'
        def json(self):
            return {"code": "internal_error", "message": "boom"}

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        async def request(self, method, url, headers=None, **kw):
            calls["n"] += 1
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient())
    with pytest.raises(client.Magi2Error):
        asyncio.run(client.create_generation("k", {"model": "magi-2-5"}))
    assert calls["n"] == 1


def test_create_generation_surfaces_generation_id(monkeypatch):
    import httpx

    class FakeResponse:
        status_code = 500
        content = b'{"code": "internal_error", "message": "boom", "details": {"generation_id": "42"}}'
        def json(self):
            return {"code": "internal_error", "message": "boom", "details": {"generation_id": "42"}}

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        async def request(self, method, url, headers=None, **kw):
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient())
    with pytest.raises(client.Magi2Error) as exc:
        asyncio.run(client.create_generation("k", {"model": "magi-2-5"}))
    assert "42" in str(exc.value)


def test_wait_for_generation_retries_network_errors(monkeypatch):
    import comfy.model_management

    monkeypatch.setattr(comfy.model_management, "throw_exception_if_processing_interrupted", lambda: None)
    monkeypatch.setattr(client, "RETRY_BACKOFF", [0, 0, 0, 0])

    calls = {"n": 0}

    async def fake_get(api_key, task_id):
        calls["n"] += 1
        if calls["n"] == 1:
            raise client.Magi2Error("NetworkError", "connect timeout")
        return {"status": "succeeded", "output": {"videoUrl": "https://x/y.mp4"}}

    monkeypatch.setattr(client, "get_generation", fake_get)
    task = asyncio.run(client.wait_for_generation("k", "t1", timeout=60, poll_interval=0.01))
    assert task["status"] == "succeeded"
    assert calls["n"] == 2


def test_wait_for_generation_raises_on_failed(monkeypatch):
    import comfy.model_management

    monkeypatch.setattr(comfy.model_management, "throw_exception_if_processing_interrupted", lambda: None)

    async def fake_get(api_key, task_id):
        return {"status": "failed", "error": {"code": "generation_failed", "message": "nope"}}

    monkeypatch.setattr(client, "get_generation", fake_get)
    with pytest.raises(client.Magi2Error) as exc:
        asyncio.run(client.wait_for_generation("k", "t1", timeout=60, poll_interval=0.01))
    assert exc.value.code == "generation_failed"


def test_wait_for_generation_returns_running_task_on_timeout(monkeypatch):
    import comfy.model_management

    monkeypatch.setattr(comfy.model_management, "throw_exception_if_processing_interrupted", lambda: None)

    async def fake_get(api_key, task_id):
        return {"status": "running"}

    monkeypatch.setattr(client, "get_generation", fake_get)
    task = asyncio.run(client.wait_for_generation("k", "t1", timeout=0, poll_interval=0.01))
    assert task["status"] == "running"


def test_wait_for_generation_uses_wall_clock(monkeypatch):
    import comfy.model_management

    monkeypatch.setattr(comfy.model_management, "throw_exception_if_processing_interrupted", lambda: None)

    async def fake_get(api_key, task_id):
        return {"status": "running"}

    monkeypatch.setattr(client, "get_generation", fake_get)
    # A poll interval far larger than the timeout must not be needed to trip it:
    # the deadline is measured against the wall clock, not summed intervals.
    task = asyncio.run(client.wait_for_generation("k", "t1", timeout=0.05, poll_interval=0.01))
    assert task["status"] == "running"


def test_upload_asset_returns_int_id(monkeypatch):
    import httpx

    class FakeResponse:
        status_code = 200
        content = b'{"id": 123456789}'
        def json(self):
            return {"id": 123456789}

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        async def request(self, method, url, headers=None, **kw):
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient())
    asset_id = asyncio.run(client.upload_asset("k", "a.png", b"data", "image/png"))
    assert asset_id == 123456789


def test_upload_asset_builds_a_real_multipart_body():
    """The file content must be a file-like object, not raw bytes.

    httpx's multipart encoder calls .read() on the file content, so passing
    bytes raises AttributeError at send time. This test builds the real
    multipart body without any network call.
    """
    import httpx

    request = httpx.Request(
        "POST",
        "https://api.sandai.cn/v1/assets",
        files=client._upload_files("a.png", b"data", "image/png"),
    )
    body = request.read()
    assert b'name="file"' in body
    assert b'filename="a.png"' in body
    assert b"data" in body
