"""Balance node.

``Magi2 Balance`` reports the organization's available balance, currency, and
snapshot time from ``GET /v1/balance``.
"""

from comfy_api.latest import io

from . import client, config


class Magi2Balance(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="Magi2_Balance",
            display_name="Magi2 Balance",
            category="api node/Magi2",
            description="Query the Sand AI organization's available balance.",
            inputs=[
                io.Combo.Input(
                    "api_key_name",
                    options=config.list_api_key_names() or ["<none>"],
                    tooltip="Which entry of api_keys.json to use.",
                ),
            ],
            outputs=[
                io.String.Output("balance", tooltip="Available balance as a decimal string."),
                io.String.Output("currency", tooltip="Currency code, for example CNY."),
                io.String.Output("as_of", tooltip="Balance snapshot time (UTC RFC 3339)."),
            ],
        )

    @classmethod
    async def execute(cls, api_key_name="") -> io.NodeOutput:
        api_key = config.get_api_key(api_key_name)
        payload = await client.get_balance(api_key)
        return io.NodeOutput(
            str(payload.get("availableBalance") or "0.00"),
            str(payload.get("currency") or ""),
            str(payload.get("asOf") or ""),
        )
