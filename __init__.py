# Magi2 - Sand AI magi-2 video generation nodes for ComfyUI.

import logging

LOGGER = logging.getLogger("magi2")

WEB_DIRECTORY = "./web"

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}

try:
    import httpx  # noqa: F401
except ImportError:  # pragma: no cover - only hit on a broken install
    LOGGER.error(
        "[Magi2] the 'httpx' package is missing. Install the dependencies with "
        "'pip install -r custom_nodes/comfyui-magi2/requirements.txt' and restart ComfyUI."
    )
    raise

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
