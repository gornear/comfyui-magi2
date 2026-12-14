"""Task lookup nodes.

``Magi2 Query Task`` is an execution node: it blocks on a known task id and
emits the finished video. ``Magi2 Task History`` is a pure UI node with no
sockets and no execution work; its frontend extension lists the local task
ledger over HTTP.
"""

import io as _io
import logging

from comfy_api.latest import io
from comfy_api.latest._input_impl.video_types import VideoFromFile

from . import client, config
from .constants import DEFAULT_POLL_INTERVAL, DEFAULT_TIMEOUT, MAX_TIMEOUT, MIN_TIMEOUT

LOGGER = logging.getLogger("magi2")


class TaskTerminalError(Exception):
    """Raised when a task has already ended without a usable video."""


def raise_if_terminal(task: dict) -> None:
    """Raise when ``task`` has finished in a state that has no video.

    A ``succeeded`` task returns normally so the caller can download it. A
    non-terminal task also returns normally so the caller can poll it.
    """
    status = task.get("status")
    if status == "succeeded" or status not in client.TERMINAL_STATUSES:
        return
    error = task.get("error") or {}
    code = error.get("code") or status
    detail = error.get("message") or f"status is {status}"
    raise TaskTerminalError(f"Task ended with {code}: {detail}")


class Magi2QueryTask(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="Magi2_QueryTask",
            display_name="Magi2 Query Task",
            category="api node/Magi2",
            description=(
                "Fetch one magi-2 task by id and wait for its video. Useful after "
                "a non-blocking submission."
            ),
            inputs=[
                io.Combo.Input(
                    "api_key_name",
                    options=config.list_api_key_names() or ["<none>"],
                    tooltip="Which entry of api_keys.json to use.",
                ),
                io.String.Input(
                    "task_id",
                    default="",
                    tooltip="Task id to query, for example from a non-blocking run.",
                ),
                io.Int.Input(
                    "timeout",
                    default=DEFAULT_TIMEOUT,
                    min=MIN_TIMEOUT,
                    max=MAX_TIMEOUT,
                    tooltip="How long to wait if the task is still running.",
                ),
                io.Float.Input(
                    "poll_interval",
                    default=DEFAULT_POLL_INTERVAL,
                    min=1.0,
                    max=60.0,
                    step=1.0,
                ),
            ],
            outputs=[
                io.Video.Output("video"),
                io.String.Output("task_id", tooltip="The task id this node queried, passed through."),
                io.String.Output("status"),
                io.Int.Output("seed"),
            ],
        )

    @classmethod
    async def execute(cls, **kwargs) -> io.NodeOutput:
        task_id = (kwargs.get("task_id") or "").strip()
        if not task_id:
            raise config.ConfigError("No task id given to Magi2 Query Task.")
        api_key = config.get_api_key(kwargs["api_key_name"])

        # Check the current state first so an already-finished task fails fast
        # instead of polling until the timeout.
        task = await client.get_generation(api_key, task_id)
        raise_if_terminal(task)

        if task.get("status") != "succeeded":
            task = await client.wait_for_generation(
                api_key,
                task_id,
                timeout=float(kwargs.get("timeout") or DEFAULT_TIMEOUT),
                poll_interval=float(kwargs.get("poll_interval") or DEFAULT_POLL_INTERVAL),
            )

        output = task.get("output") or {}
        video_url = output.get("videoUrl")
        if not video_url:
            raise client.Magi2Error("MissingVideo", f"Task {task_id} has no videoUrl")
        data = await client.download(video_url)
        LOGGER.info("[Magi2] queried task %s", task_id)
        return io.NodeOutput(
            VideoFromFile(_io.BytesIO(data)),
            task_id,
            task.get("status") or "succeeded",
            int(output.get("seed") if output.get("seed") is not None else -1),
        )


class Magi2TaskHistory(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="Magi2_TaskHistory",
            display_name="Magi2 Task History",
            category="api node/Magi2",
            description=(
                "Browse successful magi-2 tasks recorded locally. Click a row to "
                "query the task and play its video; hover for details."
            ),
            inputs=[
                io.Combo.Input(
                    "api_key_name",
                    options=config.list_api_key_names() or ["<none>"],
                    tooltip="Which entry of api_keys.json to use when querying a task.",
                ),
                io.String.Input(
                    "storage_dir",
                    default="",
                    tooltip="Where the task ledger lives. Empty uses the default.",
                ),
            ],
            outputs=[],
            is_output_node=False,
        )

    @classmethod
    def execute(cls, api_key_name="", storage_dir="") -> io.NodeOutput:
        # Everything happens in the frontend extension; there is nothing to run.
        return io.NodeOutput()
