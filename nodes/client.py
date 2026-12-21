"""Async client for the Sand AI magi-2 API.

This talks to the generation plane directly over httpx. Auth is an API key sent
as ``Authorization: Bearer <key>``. Generation is asynchronous only: a create
request returns a task id, and the caller polls the query endpoint.

Retry policy follows the API's own guidance. Query, download, and delete calls
are idempotent and are retried with backoff. Create and upload are not
idempotent, so they are never retried: a resend would create a duplicate task
(billed twice) or a duplicate asset.
"""

import asyncio
import io as _io
import logging
import random

import httpx

from .constants import (
    DEFAULT_POLL_INTERVAL,
    DEFAULT_TIMEOUT,
    MAX_NETWORK_RETRIES,
    RETRY_BACKOFF,
)

LOGGER = logging.getLogger("magi2")

API_BASE = "https://api.sandai.cn"
GENERATIONS_PATH = "/v2/generations"
ASSETS_PATH = "/v1/assets"
BALANCE_PATH = "/v1/balance"

# Per-request timeout. The read timeout only covers a single HTTP round trip;
# the overall wait for a video is bounded by the node's `timeout` parameter.
REQUEST_TIMEOUT = httpx.Timeout(connect=10.0, read=60.0, write=60.0, pool=10.0)
DOWNLOAD_TIMEOUT = httpx.Timeout(connect=10.0, read=300.0, write=60.0, pool=10.0)

# Task states that mean the task will not change again.
TERMINAL_STATUSES = {"succeeded", "failed", "canceled"}

# HTTP statuses worth retrying on an idempotent call.
RETRYABLE_STATUSES = {429, 500, 503}


class Magi2Error(Exception):
    """An error returned by the Sand AI API, or a failure talking to it."""

    def __init__(self, code: str, message: str, status: int | None = None):
        self.code = code
        self.message = message
        self.status = status
        super().__init__(f"[Magi2] API error {code}: {message}")

    @classmethod
    def from_response(cls, status: int, payload: dict) -> "Magi2Error":
        if isinstance(payload, dict) and payload.get("code"):
            code = str(payload["code"])
            message = str(payload.get("message") or payload)
            details = payload.get("details")
            if isinstance(details, dict) and details.get("generation_id"):
                message = f"{message} (generation_id={details['generation_id']})"
        else:
            code = f"HTTP{status}"
            message = str(payload)
        return cls(code, message, status)


def _headers(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}"}


def _backoff(attempt: int) -> float:
    """Return the sleep before retry ``attempt`` (0-based), plus jitter."""
    index = min(attempt, len(RETRY_BACKOFF) - 1)
    return RETRY_BACKOFF[index] + random.uniform(0, 1)


async def _request(method: str, url: str, api_key: str, retryable: bool, **kwargs) -> dict:
    """Send one request, retrying only when ``retryable`` and the failure is transient."""
    attempt = 0
    while True:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as http:
            try:
                response = await http.request(method, url, headers=_headers(api_key), **kwargs)
            except httpx.HTTPError as exc:
                if not retryable or attempt >= MAX_NETWORK_RETRIES:
                    raise Magi2Error("NetworkError", f"{method} {url} failed: {exc}") from exc
                LOGGER.warning("[Magi2] %s %s failed (%d/%d): %s", method, url, attempt + 1, MAX_NETWORK_RETRIES, exc)
                await asyncio.sleep(_backoff(attempt))
                attempt += 1
                continue
        if response.status_code >= 400:
            try:
                payload = response.json()
            except ValueError:
                payload = {"code": f"HTTP{response.status_code}", "message": response.text}
            if retryable and response.status_code in RETRYABLE_STATUSES and attempt < MAX_NETWORK_RETRIES:
                LOGGER.warning(
                    "[Magi2] %s %s returned HTTP %d (%d/%d)",
                    method, url, response.status_code, attempt + 1, MAX_NETWORK_RETRIES,
                )
                await asyncio.sleep(_backoff(attempt))
                attempt += 1
                continue
            raise Magi2Error.from_response(response.status_code, payload)
        if not response.content:
            return {}
        return response.json()


async def create_generation(api_key: str, body: dict) -> str:
    """Create a generation task and return its id. Never retried."""
    url = f"{API_BASE}{GENERATIONS_PATH}"
    payload = await _request("POST", url, api_key, retryable=False, json=body)
    task_id = payload.get("id")
    if not task_id:
        raise Magi2Error("MissingTaskId", f"Create response had no id: {payload}")
    LOGGER.info("[Magi2] created task %s (model=%s)", task_id, body.get("model"))
    return str(task_id)


async def get_generation(api_key: str, task_id: str) -> dict:
    """Return the current state of one task."""
    url = f"{API_BASE}{GENERATIONS_PATH}/{task_id}"
    return await _request("GET", url, api_key, retryable=True)


async def wait_for_generation(
    api_key: str,
    task_id: str,
    timeout: float = DEFAULT_TIMEOUT,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
) -> dict:
    """Poll a task until it reaches a terminal state or the timeout elapses.

    Raises ``Magi2Error`` on failure or when polling keeps failing. On timeout
    the still-running task dict is returned so the caller can report the task id
    instead of failing the workflow. If ComfyUI's Cancel button is pressed while
    waiting, the interrupt is re-raised so ComfyUI can unwind.
    """
    import time

    import comfy.model_management as model_management

    start = time.monotonic()
    consecutive_network_errors = 0
    while True:
        model_management.throw_exception_if_processing_interrupted()
        try:
            task = await get_generation(api_key, task_id)
        except Magi2Error as exc:
            # A transient network failure must not kill a task that is still
            # generating. Retry a bounded number of times before giving up.
            if exc.code != "NetworkError":
                raise
            consecutive_network_errors += 1
            if consecutive_network_errors > MAX_NETWORK_RETRIES:
                raise Magi2Error(
                    "NetworkError",
                    f"Task {task_id} could not be polled after "
                    f"{MAX_NETWORK_RETRIES} consecutive network errors: {exc.message}. "
                    f"The task may still be running; query it later with Magi2 Query Task.",
                ) from exc
            LOGGER.warning(
                "[Magi2] task %s poll failed (%d/%d): %s",
                task_id, consecutive_network_errors, MAX_NETWORK_RETRIES, exc.message,
            )
            await asyncio.sleep(poll_interval)
            continue
        consecutive_network_errors = 0
        status = task.get("status")
        if status == "succeeded":
            return task
        if status in TERMINAL_STATUSES:
            error = task.get("error") or {}
            raise Magi2Error(
                str(error.get("code") or status),
                str(error.get("message") or f"Task {task_id} ended with status {status}"),
            )
        elapsed = time.monotonic() - start
        if elapsed >= timeout:
            # The task is still running, not failed. Return it so the caller can
            # hand the task id to the user instead of failing the workflow.
            LOGGER.info(
                "[Magi2] task %s still %s after %ds; returning without waiting further",
                task_id, status, int(elapsed),
            )
            return task
        LOGGER.info("[Magi2] task %s status=%s elapsed=%ds/%ds", task_id, status, int(elapsed), int(timeout))
        await asyncio.sleep(poll_interval)


def _upload_files(filename: str, data: bytes, content_type: str) -> dict:
    """Build the multipart ``files`` mapping for one upload.

    httpx's multipart encoder calls ``.read()`` on the file content, so the
    content must be a file-like object; raw bytes raise ``AttributeError`` at
    send time.
    """
    return {"file": (filename, _io.BytesIO(data), content_type)}


async def upload_asset(api_key: str, filename: str, data: bytes, content_type: str) -> int:
    """Upload one file and return its numeric asset id. Never retried."""
    url = f"{API_BASE}{ASSETS_PATH}"
    payload = await _request("POST", url, api_key, retryable=False, files=_upload_files(filename, data, content_type))
    asset_id = payload.get("id")
    if asset_id is None:
        raise Magi2Error("MissingAssetId", f"Upload response had no id: {payload}")
    LOGGER.info("[Magi2] uploaded asset %s (%s, %d bytes)", asset_id, filename, len(data))
    return int(asset_id)


async def get_asset(api_key: str, asset_id: str) -> dict:
    """Return one asset's access record."""
    url = f"{API_BASE}{ASSETS_PATH}/{asset_id}"
    return await _request("GET", url, api_key, retryable=True)


async def delete_asset(api_key: str, asset_id: str) -> None:
    """Delete one asset."""
    url = f"{API_BASE}{ASSETS_PATH}/{asset_id}"
    await _request("DELETE", url, api_key, retryable=True)
    LOGGER.info("[Magi2] deleted asset %s", asset_id)


async def get_balance(api_key: str) -> dict:
    """Return the organization's available balance."""
    url = f"{API_BASE}{BALANCE_PATH}"
    return await _request("GET", url, api_key, retryable=True)


async def download(url: str) -> bytes:
    """Download a generated video into memory."""
    attempt = 0
    while True:
        async with httpx.AsyncClient(timeout=DOWNLOAD_TIMEOUT) as http:
            try:
                response = await http.get(url)
            except httpx.HTTPError as exc:
                if attempt >= MAX_NETWORK_RETRIES:
                    raise Magi2Error("DownloadError", f"Could not download {url}: {exc}") from exc
                await asyncio.sleep(_backoff(attempt))
                attempt += 1
                continue
        if response.status_code >= 400:
            if response.status_code in RETRYABLE_STATUSES and attempt < MAX_NETWORK_RETRIES:
                await asyncio.sleep(_backoff(attempt))
                attempt += 1
                continue
            raise Magi2Error("DownloadError", f"Download {url} returned HTTP {response.status_code}")
        return response.content
