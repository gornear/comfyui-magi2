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

try:
    from .nodes.nodes_video import Magi2ReferenceToVideo, Magi2TextToVideo

    NODE_CLASS_MAPPINGS.update(
        {
            "Magi2_TextToVideo": Magi2TextToVideo,
            "Magi2_ReferenceToVideo": Magi2ReferenceToVideo,
        }
    )
    NODE_DISPLAY_NAME_MAPPINGS.update(
        {
            "Magi2_TextToVideo": "Magi2 Text to Video",
            "Magi2_ReferenceToVideo": "Magi2 Reference to Video",
        }
    )
except ImportError as exc:  # pragma: no cover - only hit outside ComfyUI
    LOGGER.debug("[Magi2] generation nodes not registered: %s", exc)

try:
    from .nodes.nodes_task import Magi2QueryTask, Magi2TaskHistory

    NODE_CLASS_MAPPINGS.update(
        {
            "Magi2_QueryTask": Magi2QueryTask,
            "Magi2_TaskHistory": Magi2TaskHistory,
        }
    )
    NODE_DISPLAY_NAME_MAPPINGS.update(
        {
            "Magi2_QueryTask": "Magi2 Query Task",
            "Magi2_TaskHistory": "Magi2 Task History",
        }
    )
except ImportError as exc:  # pragma: no cover - only hit outside ComfyUI
    LOGGER.debug("[Magi2] task nodes not registered: %s", exc)

try:
    from .nodes.nodes_asset import Magi2AssetID, Magi2AssetManager
    from .nodes.nodes_balance import Magi2Balance

    NODE_CLASS_MAPPINGS.update(
        {
            "Magi2_AssetID": Magi2AssetID,
            "Magi2_AssetManager": Magi2AssetManager,
            "Magi2_Balance": Magi2Balance,
        }
    )
    NODE_DISPLAY_NAME_MAPPINGS.update(
        {
            "Magi2_AssetID": "Magi2 Asset ID",
            "Magi2_AssetManager": "Magi2 Asset Manager",
            "Magi2_Balance": "Magi2 Balance",
        }
    )
except ImportError as exc:  # pragma: no cover - only hit outside ComfyUI
    LOGGER.debug("[Magi2] asset and balance nodes not registered: %s", exc)

try:
    from .nodes.routes import register_routes

    register_routes()
except (ImportError, AttributeError) as exc:  # pragma: no cover - only outside ComfyUI
    LOGGER.debug("[Magi2] HTTP routes not registered: %s", exc)

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
