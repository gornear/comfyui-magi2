// Balance display for the Magi2 Balance node.
//
// This is a pure UI node: it has no outputs and never enters the ComfyUI
// execution queue. The balance is fetched from the /magi2/balance route when
// the node opens, when the credential changes, and when Refresh is clicked.
// There is no timer.

import { app } from "../../../scripts/app.js";
import { el, fetchJson, widgetValue } from "./magi2_common.js";

const NODE_NAME = "Magi2_Balance";

// ComfyUI's DOM widget container resets native button styling, so the button is
// styled explicitly to look like a button.
const BUTTON_STYLE = {
	padding: "4px 10px",
	fontSize: "11px",
	cursor: "pointer",
	color: "#eee",
	background: "#3a3a3a",
	border: "1px solid #555",
	borderRadius: "4px",
};

function buildBalance(node) {
	const container = el("div", {
		style: { display: "flex", flexDirection: "column", gap: "6px", padding: "4px", width: "100%" },
	});

	const refreshButton = el("button", {
		style: { ...BUTTON_STYLE, alignSelf: "flex-start" },
	}, "Refresh");

	const amount = el("div", {
		style: { fontSize: "20px", fontWeight: "700", color: "#10b981", textAlign: "center" },
	}, "—");

	const meta = el("div", {
		style: { fontSize: "11px", color: "#888", textAlign: "center" },
	}, "");

	const status = el("div", {
		style: { fontSize: "11px", color: "#aaa", minHeight: "14px" },
	}, "");

	container.append(refreshButton, amount, meta, status);

	async function refresh() {
		status.textContent = "Loading…";
		try {
			const payload = await fetchJson("/magi2/balance", {
				api_key_name: widgetValue(node, "api_key_name", ""),
			});
			amount.textContent = `${payload.availableBalance ?? "0.00"} ${payload.currency ?? ""}`.trim();
			meta.textContent = payload.asOf ? `as of ${payload.asOf}` : "";
			status.textContent = "";
		} catch (error) {
			amount.textContent = "—";
			meta.textContent = "";
			status.textContent = `Balance failed: ${error.message}`;
		}
	}

	refreshButton.addEventListener("click", refresh);

	const widget = node.widgets?.find((w) => w.name === "api_key_name");
	if (widget) {
		const original = widget.callback;
		widget.callback = function (...args) {
			const result = original?.apply(this, args);
			refresh();
			return result;
		};
	}

	refresh();
	return container;
}

app.registerExtension({
	name: "magi2.balance",
	async beforeRegisterNodeDef(nodeType, nodeData) {
		if (nodeData.name !== NODE_NAME) return;
		const onNodeCreated = nodeType.prototype.onNodeCreated;
		nodeType.prototype.onNodeCreated = function () {
			const result = onNodeCreated?.apply(this, arguments);
			this.addDOMWidget("magi2_balance_display", "div", buildBalance(this), {
				serialize: false,
				hideOnZoom: false,
			});
			return result;
		};
	},
});
