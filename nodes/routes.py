"""HTTP routes for the magi2 frontends.

The asset manager and task history are DOM widgets driven by JavaScript, so
they need data the node schema cannot carry. These routes serve that data.

Security notes:

* Routes never return an API key. Only ``customName`` values and business data
  leave the process.
* Routes are served by ComfyUI's own aiohttp server on its normal local port.
"""

import asyncio
import logging
import time

from aiohttp import web

from . import client, config, ledger

LOGGER = logging.getLogger("magi2")

# The asset query endpoint allows 20 requests per minute per organization.
# Five concurrent requests stay well under that while still being fast.
SWEEP_CONCURRENCY = 5

# A signed asset URL is valid for 60 minutes. A URL fetched at or before this
# age is treated as stale and re-fetched before use.
URL_TTL_SECONDS = 60 * 60


class RateLimiter:
    """A sliding-window limiter for the asset query endpoint.

    The API allows 20 asset queries per 60 seconds per organization. This
    tracks the timestamps of recent calls and waits only as long as needed
    when the window is full, so a small ledger is fetched instantly and a
    large one is spread out to fit the limit.
    """

    def __init__(self, max_calls: int = 20, window: float = 60.0):
        self.max_calls = max_calls
        self.window = window
        self._calls: list[float] = []
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                self._calls = [t for t in self._calls if now - t < self.window]
                if len(self._calls) < self.max_calls:
                    self._calls.append(now)
                    return
                await asyncio.sleep(self.window - (now - self._calls[0]))


ASSET_LIMITER = RateLimiter()


def _url_is_fresh(record: dict, now: float) -> bool:
    """Return True when the record's cached URL is still within its TTL."""
    fetched_at = record.get("urlFetchedAt")
    if not record.get("url") or fetched_at is None:
        return False
    return (now - float(fetched_at)) < URL_TTL_SECONDS


def _error(message: str, status: int = 400) -> web.Response:
    return web.json_response({"error": message}, status=status)


def _config_payload() -> dict:
    """Return the available credential names, never the secrets."""
    return {"names": config.list_api_key_names()}


async def _sweep_assets(api_key: str, records: list[dict]) -> list[dict]:
    """Verify each asset still exists, marking missing ones.

    ``GET /v1/assets/{id}`` returns only a signed URL, so this confirms
    existence and yields a fresh URL; it cannot recover filename, type, or
    upload time. A record whose cached URL is still fresh is left untouched,
    so a manual verify only re-fetches what has expired. Runs with bounded
    concurrency and a sliding-window limiter to respect the rate limit.
    """
    semaphore = asyncio.Semaphore(SWEEP_CONCURRENCY)
    now = time.time()

    async def check(record: dict) -> dict:
        result = dict(record)
        if _url_is_fresh(record, now):
            result["missing"] = False
            return result
        async with semaphore:
            await ASSET_LIMITER.acquire()
            try:
                asset = await client.get_asset(api_key, str(record.get("assetId")))
                result["missing"] = False
                result["url"] = asset.get("url") or ""
                result["urlFetchedAt"] = time.time()
            except client.Magi2Error as exc:
                if exc.code in ("asset_not_found", "HTTP404"):
                    result["missing"] = True
                    result["url"] = ""
                else:
                    result["missing"] = False
                    result["error"] = exc.message
        return result

    return list(await asyncio.gather(*(check(record) for record in records)))


async def handle_config(request: web.Request) -> web.Response:
    return web.json_response(_config_payload())


async def handle_assets(request: web.Request) -> web.Response:
    storage_dir = request.query.get("storage_dir", "")
    records = ledger.read_assets(storage_dir)
    if request.query.get("verify") == "1" and records:
        api_key_name = request.query.get("api_key_name", "")
        try:
            api_key = config.get_api_key(api_key_name)
        except config.ConfigError as exc:
            return _error(str(exc))
        records = await _sweep_assets(api_key, records)
    return web.json_response({"items": records})


def _existing_filenames(storage_dir: str) -> set[str]:
    """Return the filenames already recorded in the asset ledger."""
    return {str(r.get("filename")) for r in ledger.read_assets(storage_dir) if r.get("filename")}


async def handle_upload(request: web.Request) -> web.Response:
    storage_dir = request.query.get("storage_dir", "")
    api_key_name = request.query.get("api_key_name", "")
    force = request.query.get("force") == "1"
    try:
        api_key = config.get_api_key(api_key_name)
    except config.ConfigError as exc:
        return _error(str(exc))

    reader = await request.multipart()
    field = await reader.next()
    if field is None or field.name != "file":
        return _error("Expected a single 'file' field.")
    filename = field.filename or "upload"
    if not force and filename in _existing_filenames(storage_dir):
        return web.json_response({"skipped": filename, "reason": "already recorded"})
    data = await field.read(decode=False)
    content_type = field.headers.get("Content-Type") or "application/octet-stream"
    try:
        asset_id = await client.upload_asset(api_key, filename, data, content_type)
    except client.Magi2Error as exc:
        return _error(str(exc))
    record = {
        "assetId": str(asset_id),
        "type": _guess_type(filename, content_type),
        "filename": filename,
        "uploadedAt": _now(),
    }
    ledger.add_asset(storage_dir, record)
    return web.json_response({"item": record})


async def handle_delete(request: web.Request) -> web.Response:
    storage_dir = request.query.get("storage_dir", "")
    api_key_name = request.query.get("api_key_name", "")
    asset_id = request.match_info.get("asset_id", "")
    try:
        api_key = config.get_api_key(api_key_name)
    except config.ConfigError as exc:
        return _error(str(exc))
    try:
        await client.delete_asset(api_key, asset_id)
    except client.Magi2Error as exc:
        if exc.code not in ("asset_not_found", "HTTP404"):
            return _error(str(exc))
    ledger.remove_asset(storage_dir, asset_id)
    return web.json_response({"deleted": asset_id})


async def handle_tasks(request: web.Request) -> web.Response:
    storage_dir = request.query.get("storage_dir", "")
    return web.json_response({"items": ledger.read_tasks(storage_dir)})


async def _refresh_task(api_key: str, storage_dir: str, task_id: str) -> dict:
    """Query one task, update its ledger record, and return the merged record.

    A 404 means the task has passed its retention window; the record is marked
    ``expired`` so the frontend can show it and stop re-querying.
    """
    try:
        task = await client.get_generation(api_key, task_id)
    except client.Magi2Error as exc:
        if exc.code in ("generation_not_found", "HTTP404"):
            ledger.update_task(storage_dir, task_id, {"expired": True})
            return {"taskId": task_id, "expired": True}
        raise
    output = task.get("output") or {}
    changes = {
        "expired": False,
        "status": task.get("status"),
        "videoUrl": output.get("videoUrl"),
        "urlExpiresAt": output.get("urlExpiresAt"),
        "duration": output.get("duration"),
        "aspectRatio": output.get("aspectRatio"),
        "resolution": output.get("resolution"),
        "seed": output.get("seed"),
        "width": output.get("width"),
        "height": output.get("height"),
        "mediaDuration": output.get("mediaDuration"),
        "createdAt": task.get("createdAt"),
    }
    changes = {k: v for k, v in changes.items() if v is not None}
    merged = ledger.update_task(storage_dir, task_id, changes)
    return merged or {"taskId": task_id, **changes}


async def handle_task_refresh(request: web.Request) -> web.Response:
    storage_dir = request.query.get("storage_dir", "")
    api_key_name = request.query.get("api_key_name", "")
    task_id = request.match_info.get("task_id", "")
    try:
        api_key = config.get_api_key(api_key_name)
    except config.ConfigError as exc:
        return _error(str(exc))
    try:
        record = await _refresh_task(api_key, storage_dir, task_id)
    except client.Magi2Error as exc:
        return _error(str(exc))
    return web.json_response({"item": record})


async def handle_balance(request: web.Request) -> web.Response:
    api_key_name = request.query.get("api_key_name", "")
    try:
        api_key = config.get_api_key(api_key_name)
        payload = await client.get_balance(api_key)
    except (config.ConfigError, client.Magi2Error) as exc:
        return _error(str(exc))
    return web.json_response(payload)


def _guess_type(filename: str, content_type: str) -> str:
    """Classify an upload as image, video, or audio."""
    if content_type.startswith("image/"):
        return "image"
    if content_type.startswith("video/"):
        return "video"
    if content_type.startswith("audio/"):
        return "audio"
    lowered = filename.lower()
    if lowered.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".gif", ".heic", ".heif")):
        return "image"
    if lowered.endswith((".mp4", ".mov")):
        return "video"
    if lowered.endswith((".wav", ".mp3")):
        return "audio"
    return "unknown"


def _now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def register_routes() -> None:
    """Attach the routes to ComfyUI's aiohttp server."""
    from server import PromptServer

    routes = PromptServer.instance.routes  # noqa: F841 - fails fast if no server
    routes.get("/magi2/config")(handle_config)
    routes.get("/magi2/assets")(handle_assets)
    routes.post("/magi2/assets/upload")(handle_upload)
    routes.delete("/magi2/assets/{asset_id}")(handle_delete)
    routes.get("/magi2/tasks")(handle_tasks)
    routes.get("/magi2/tasks/{task_id}/refresh")(handle_task_refresh)
    routes.get("/magi2/balance")(handle_balance)
    LOGGER.info("[Magi2] registered HTTP routes")
