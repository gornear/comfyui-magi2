"""The two magi-2.5 generation nodes.

magi-2.5 has one model and one ``parts`` structure: text-only and reference
generation differ only by whether reference parts are present. Two nodes keep
the text-only UI clean, because ``io.Autogrow`` maxima are fixed at
node-definition time and a single node would show empty reference slots to a
text-only user.

Reference slots accept a ``STRING`` only: a public HTTPS URL or an
``asset://<id>`` reference. Local media is uploaded through the asset manager,
which is the only place that talks to ``/v1/assets``; the generation node never
uploads, so it never re-uploads on every run.

Outputs are the video, the task id, the status, and the seed.
"""

import io as _io
import logging

from comfy_api.latest import io
from comfy_api.latest._input_impl.video_types import VideoFromFile
from comfy_execution.graph_utils import ExecutionBlocker

from . import client, config, ledger
from .constants import (
    ASPECT_RATIOS,
    DEFAULT_POLL_INTERVAL,
    DEFAULT_TIMEOUT,
    MAX_TIMEOUT,
    MIN_TIMEOUT,
    MODELS,
    RESOLUTIONS,
)

LOGGER = logging.getLogger("magi2")


def _reference(value: str) -> dict:
    """Turn a reference string into the API's asset object.

    An ``asset://<id>`` reference becomes ``{"assetId": "<id>"}``; anything else
    is passed through as a public URL.
    """
    text = (value or "").strip()
    if text.startswith("asset://"):
        return {"assetId": text[len("asset://"):]}
    return {"url": text}


def build_parts(prompt: str, images: list[str], videos: list[str], audios: list[str]) -> list[dict]:
    """Build the ``parts`` array: exactly one text part, then references in order."""
    parts: list[dict] = [{"type": "text", "text": prompt}]
    for value in images:
        parts.append({"type": "reference_image", "image": _reference(value)})
    for value in videos:
        parts.append({"type": "reference_video", "video": _reference(value)})
    for value in audios:
        parts.append({"type": "reference_audio", "audio": _reference(value)})
    return parts


def build_body(model_id: str, parts: list[dict], params: dict) -> dict:
    """Assemble a create-generation request body.

    Optional keys are omitted when they carry no value: ``seed`` when negative
    (the API picks a random one), ``enhancePrompt`` when ``None`` (the model
    default), and ``safetyIdentifier`` when empty.
    """
    body: dict = {
        "model": model_id,
        "parts": parts,
        "duration": int(params["duration"]),
        "aspectRatio": params["aspect_ratio"],
        "resolution": params["resolution"],
        "generateAudio": bool(params["generate_audio"]),
        "watermark": bool(params["watermark"]),
    }
    if int(params["seed"]) >= 0:
        body["seed"] = int(params["seed"])
    if params.get("enhance_prompt") is not None:
        body["enhancePrompt"] = bool(params["enhance_prompt"])
    if (params.get("safety_identifier") or "").strip():
        body["safetyIdentifier"] = params["safety_identifier"].strip()
    return body


def _blocked_video(reason: str) -> ExecutionBlocker:
    """Return a blocker for the video output when no video is available."""
    return ExecutionBlocker(reason)


def _collect_autogrow(slots: dict | None) -> list[str]:
    """Return connected autogrow slot values, ordered by the numeric key suffix."""
    if not slots:
        return []
    ordered = sorted(
        slots.items(),
        key=lambda item: int(item[0].rsplit("_", 1)[-1]) if item[0].rsplit("_", 1)[-1].isdigit() else 0,
    )
    return [value for _, value in ordered if value]


def _task_record(task_id: str, task: dict, params: dict) -> dict:
    """Build the ledger record for a successful task."""
    output = task.get("output") or {}
    return {
        "taskId": task_id,
        "status": task.get("status") or "succeeded",
        "prompt": params.get("prompt") or "",
        "model": MODELS[params["model"]].model_id,
        "duration": output.get("duration"),
        "aspectRatio": output.get("aspectRatio"),
        "resolution": output.get("resolution"),
        "seed": output.get("seed"),
        "videoUrl": output.get("videoUrl"),
        "urlExpiresAt": output.get("urlExpiresAt"),
        "createdAt": task.get("createdAt"),
    }


async def run_generation(model_id: str, params: dict) -> io.NodeOutput:
    """Submit a generation task and either wait for it or return the task id."""
    parts = build_parts(
        params.get("prompt") or "",
        params.get("images") or [],
        params.get("videos") or [],
        params.get("audios") or [],
    )
    body = build_body(model_id, parts, params)
    api_key = config.get_api_key(params["api_key_name"])
    LOGGER.info(
        "[Magi2] submitting %s (duration=%s, aspect=%s, parts=%d)",
        model_id, body["duration"], body["aspectRatio"], len(parts),
    )
    task_id = await client.create_generation(api_key, body)

    if params.get("non_blocking"):
        LOGGER.info("[Magi2] submitted task %s (non-blocking)", task_id)
        return io.NodeOutput(
            _blocked_video("Non-blocking mode returns no video."),
            task_id,
            "queued",
            -1,
        )

    task = await client.wait_for_generation(
        api_key,
        task_id,
        timeout=float(params.get("timeout") or DEFAULT_TIMEOUT),
        poll_interval=float(params.get("poll_interval") or DEFAULT_POLL_INTERVAL),
    )
    if task.get("status") != "succeeded":
        # The wait timed out while the task was still running. Do not fail the
        # workflow: return the task id so the user can check it later with
        # Magi2 Query Task.
        status = task.get("status") or "running"
        LOGGER.info("[Magi2] task %s still %s at timeout; returning task id", task_id, status)
        reason = (
            f"Timed out after {int(float(params.get('timeout') or DEFAULT_TIMEOUT))}s; "
            f"the video is not ready yet (task status: {status}). "
            f"Query the task later with Magi2 Query Task."
        )
        return io.NodeOutput(_blocked_video(reason), task_id, status, -1)
    output = task.get("output") or {}
    video_url = output.get("videoUrl")
    if not video_url:
        raise client.Magi2Error("MissingVideo", f"Task {task_id} succeeded without a videoUrl")
    data = await client.download(video_url)
    ledger.add_task(params.get("storage_dir") or "", _task_record(task_id, task, params))
    LOGGER.info("[Magi2] task %s finished (%d bytes)", task_id, len(data))
    return io.NodeOutput(
        VideoFromFile(_io.BytesIO(data)),
        task_id,
        task.get("status") or "succeeded",
        int(output.get("seed") if output.get("seed") is not None else -1),
    )


def _base_inputs() -> list:
    """Inputs every generation node has, regardless of usage."""
    return [
        io.Combo.Input(
            "api_key_name",
            options=config.list_api_key_names() or ["<none>"],
            tooltip="Which entry of api_keys.json to use.",
        ),
        io.Combo.Input("model", options=list(MODELS), default="magi-2-5"),
        io.String.Input(
            "prompt",
            default="",
            multiline=True,
            tooltip="Text prompt describing the video to generate.",
        ),
        io.Int.Input("duration", default=5, min=4, max=30, tooltip="Output length in seconds."),
        io.Combo.Input("aspect_ratio", options=ASPECT_RATIOS, default="adaptive"),
        io.Combo.Input("resolution", options=RESOLUTIONS, default="1080p"),
        io.Boolean.Input("enhance_prompt", default=False, tooltip="Enable prompt enhancement."),
        io.Boolean.Input("generate_audio", default=True),
        io.Int.Input("seed", default=-1, min=-1, max=4294967295, tooltip="-1 picks a random seed."),
        io.Boolean.Input("watermark", default=False),
        io.String.Input("safety_identifier", default="", tooltip="Optional end-user identifier, 1-64 chars."),
        io.Boolean.Input("non_blocking", default=False, tooltip="Return the task id immediately instead of waiting."),
        io.String.Input("storage_dir", default="", tooltip="Where to record successful tasks. Empty uses the default."),
        io.Int.Input("timeout", default=DEFAULT_TIMEOUT, min=MIN_TIMEOUT, max=MAX_TIMEOUT),
        io.Float.Input("poll_interval", default=DEFAULT_POLL_INTERVAL, min=1.0, max=60.0, step=1.0),
    ]


def _base_outputs() -> list:
    """Outputs every generation node has."""
    return [
        io.Video.Output("video"),
        io.String.Output("task_id"),
        io.String.Output("status"),
        io.Int.Output("seed"),
    ]


def _autogrow(name: str, prefix: str, maximum: int, tooltip: str) -> io.Autogrow.Input:
    return io.Autogrow.Input(
        name,
        optional=True,
        template=io.Autogrow.TemplatePrefix(
            input=io.String.Input(prefix.rstrip("_")),
            prefix=prefix,
            min=0,
            max=maximum,
        ),
        tooltip=tooltip,
    )


def _params(kwargs: dict) -> dict:
    """Collect the shared parameters from the node kwargs."""
    return {
        "api_key_name": kwargs["api_key_name"],
        "model": kwargs["model"],
        "prompt": kwargs.get("prompt") or "",
        "duration": kwargs["duration"],
        "aspect_ratio": kwargs["aspect_ratio"],
        "resolution": kwargs["resolution"],
        "enhance_prompt": kwargs["enhance_prompt"],
        "generate_audio": kwargs["generate_audio"],
        "seed": kwargs["seed"],
        "watermark": kwargs["watermark"],
        "safety_identifier": kwargs.get("safety_identifier") or "",
        "non_blocking": kwargs["non_blocking"],
        "storage_dir": kwargs.get("storage_dir") or "",
        "timeout": kwargs["timeout"],
        "poll_interval": kwargs["poll_interval"],
    }


class Magi2TextToVideo(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="Magi2_TextToVideo",
            display_name="Magi2 Text to Video",
            category="api node/Magi2",
            description="Generate a video from a text prompt with magi-2.5.",
            inputs=_base_inputs(),
            outputs=_base_outputs(),
        )

    @classmethod
    async def execute(cls, **kwargs) -> io.NodeOutput:
        return await run_generation(MODELS[kwargs["model"]].model_id, _params(kwargs))


class Magi2ReferenceToVideo(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        spec = MODELS["magi-2-5"]
        return io.Schema(
            node_id="Magi2_ReferenceToVideo",
            display_name="Magi2 Reference to Video",
            category="api node/Magi2",
            description="Generate a video from a prompt and reference images, videos, and audio.",
            inputs=[
                *_base_inputs(),
                _autogrow(
                    "reference_images", "reference_image_", spec.max_images,
                    "Reference images: a public HTTPS URL or an asset:// reference.",
                ),
                _autogrow(
                    "reference_videos", "reference_video_", spec.max_videos,
                    "Reference videos: a public HTTPS URL or an asset:// reference.",
                ),
                _autogrow(
                    "reference_audios", "reference_audio_", spec.max_audios,
                    "Reference audio: a public HTTPS URL or an asset:// reference.",
                ),
            ],
            outputs=_base_outputs(),
        )

    @classmethod
    async def execute(cls, **kwargs) -> io.NodeOutput:
        params = _params(kwargs)
        params["images"] = _collect_autogrow(kwargs.get("reference_images"))
        params["videos"] = _collect_autogrow(kwargs.get("reference_videos"))
        params["audios"] = _collect_autogrow(kwargs.get("reference_audios"))
        return await run_generation(MODELS[kwargs["model"]].model_id, params)
