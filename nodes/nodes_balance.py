"""Balance node.

``Magi2 Balance`` is a pure UI node: it has no outputs and no execution work.
Its frontend extension fetches the organization's available balance from
``GET /v1/balance`` through the ``/magi2/balance`` route and shows it, with a
Refresh button. The balance is fetched when the node opens, when the credential
changes, and when Refresh is clicked; there is no timer.
"""

from comfy_api.latest import io

from . import config


class Magi2Balance(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="Magi2_Balance",
            display_name="Magi2 Balance",
            category="api node/Magi2",
            description="Show the Sand AI organization's available balance.",
            inputs=[
                io.Combo.Input(
                    "api_key_name",
                    options=config.list_api_key_names() or ["<none>"],
                    tooltip="Which entry of api_keys.json to use.",
                ),
            ],
            outputs=[],
            is_output_node=False,
        )

    @classmethod
    def execute(cls, api_key_name="") -> io.NodeOutput:
        # Everything happens in the frontend extension; there is nothing to run.
        return io.NodeOutput()
