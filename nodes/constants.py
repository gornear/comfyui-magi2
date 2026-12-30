"""Static model capability table and shared limits for magi2 nodes.

The Sand AI API has no endpoint that reports which models an account has
opened, so the node schemas are driven by this table instead. Values are taken
from the official MAGI-2.5 API reference.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    """Capabilities and limits for one magi-2 model."""

    model_id: str
    resolutions: list[str]
    default_resolution: str
    aspect_ratios: list[str]
    duration_min: int
    duration_max: int
    duration_default: int
    max_images: int
    max_videos: int
    max_audios: int
    max_parts: int


MODELS: dict[str, ModelSpec] = {
    "magi-2-5": ModelSpec(
        model_id="magi-2-5",
        resolutions=["1080p"],
        default_resolution="1080p",
        aspect_ratios=["adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"],
        duration_min=4,
        duration_max=30,
        duration_default=5,
        max_images=50,
        max_videos=10,
        max_audios=10,
        max_parts=71,
    ),
}

# Output resolutions accepted by every magi-2 model.
RESOLUTIONS = ["1080p"]

# Aspect ratios accepted by every magi-2 model.
ASPECT_RATIOS = ["adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16"]

# API limits for a single uploaded file, in bytes.
IMAGE_MAX_BYTES = 30_000_000
VIDEO_MAX_BYTES = 200_000_000
AUDIO_MAX_BYTES = 15_000_000

# Task polling defaults.
DEFAULT_TIMEOUT = 1800
MIN_TIMEOUT = 300
MAX_TIMEOUT = 86400
DEFAULT_POLL_INTERVAL = 10.0

# Retry policy for idempotent calls. Backoff is capped at the last value.
RETRY_BACKOFF = [10, 20, 40, 60]
MAX_NETWORK_RETRIES = 5

# Default directory name for the local asset and task ledgers.
DEFAULT_LEDGER_DIRNAME = "magi2_assets"
