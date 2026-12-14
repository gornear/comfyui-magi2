"""Asset nodes.

``Magi2 Asset ID`` turns a typed asset id into an ``asset://`` reference for the
generation nodes. ``Magi2 Asset Manager`` is a pure UI node whose frontend
extension uploads, lists, copies, and deletes assets over HTTP.
"""

from comfy_api.latest import io

from . import config


def build_asset_uri(asset_id: str) -> str:
    """Return an ``asset://`` URI for ``asset_id``."""
    asset_id = (asset_id or "").strip()
    if not asset_id:
        raise ValueError("No asset id given. Type the asset id you want to reference.")
    if asset_id.startswith("asset://"):
        return asset_id
    return f"asset://{asset_id}"


class Magi2AssetID(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="Magi2_AssetID",
            display_name="Magi2 Asset ID",
            category="api node/Magi2",
            description=(
                "Type an asset id and get an asset:// reference for the generation "
                "nodes. A full asset:// URI is also accepted."
            ),
            inputs=[
                io.String.Input(
                    "asset_id",
                    default="",
                    tooltip="Asset id, for example 123456789. A full asset:// URI is also accepted.",
                ),
            ],
            outputs=[io.String.Output("asset", tooltip="asset://<id> reference.")],
        )

    @classmethod
    def execute(cls, asset_id="") -> io.NodeOutput:
        return io.NodeOutput(build_asset_uri(asset_id))


class Magi2AssetManager(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="Magi2_AssetManager",
            display_name="Magi2 Asset Manager",
            category="api node/Magi2",
            description=(
                "Upload local media to Sand AI, list uploaded assets, copy an id, "
                "delete, and verify existence. Requires api_keys.json."
            ),
            inputs=[
                io.Combo.Input(
                    "api_key_name",
                    options=config.list_api_key_names() or ["<none>"],
                    tooltip="Which entry of api_keys.json to use for the asset API.",
                ),
                io.String.Input(
                    "storage_dir",
                    default="",
                    tooltip="Where the asset ledger lives. Empty uses the default.",
                ),
            ],
            outputs=[],
            is_output_node=False,
        )

    @classmethod
    def execute(cls, api_key_name="", storage_dir="") -> io.NodeOutput:
        # Everything happens in the frontend extension; there is nothing to run.
        return io.NodeOutput()
