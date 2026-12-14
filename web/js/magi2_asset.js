// Asset manager for the Magi2 Asset Manager node.
//
// The Sand AI API has no asset list endpoint, so the list comes from the local
// ledger. This extension uploads local files (serially, because upload is
// non-idempotent and rate-limited), lists them, copies an id on click, deletes
// (server + ledger), and verifies existence against the server.

import { app } from "../../../scripts/app.js";
import {
	copyText,
	debounce,
	el,
	fetchJson,
	typeBadge,
	widgetValue,
} from "./magi2_common.js";

const NODE_NAME = "Magi2_AssetManager";

const { api } = window.comfyAPI?.api ?? {};

// ComfyUI's DOM widget container resets native button styling, so buttons are
// styled explicitly to look like buttons.
const BUTTON_STYLE = {
	padding: "4px 10px",
	fontSize: "11px",
	cursor: "pointer",
	color: "#eee",
	background: "#3a3a3a",
	border: "1px solid #555",
	borderRadius: "4px",
};

function buildPicker(node) {
	const container = el("div", {
		style: { display: "flex", flexDirection: "column", gap: "6px", padding: "4px", width: "100%" },
	});

	const fileInput = el("input", {
		type: "file",
		multiple: "",
		style: { width: "100%", fontSize: "11px" },
	});

	const uploadButton = el("button", {
		style: BUTTON_STYLE,
	}, "Upload selected");

	const verifyButton = el("button", {
		style: BUTTON_STYLE,
	}, "Verify against server");

	const search = el("input", {
		type: "text",
		placeholder: "Filter by filename or id…",
		style: { width: "100%", padding: "2px 6px" },
	});

	const list = el("div", {
		style: {
			display: "flex",
			flexDirection: "column",
			gap: "2px",
			maxHeight: "260px",
			overflowY: "auto",
			border: "1px solid #333",
			borderRadius: "4px",
		},
	});

	const status = el("div", {
		style: { fontSize: "11px", color: "#aaa", minHeight: "14px" },
	});

	container.append(fileInput, el("div", { style: { display: "flex", gap: "6px" } }, [uploadButton, verifyButton]), search, list, status);

	let assets = [];

	function renderList() {
		const query = search.value.trim().toLowerCase();
		const rows = assets
			.filter((asset) => !query
				|| (asset.filename || "").toLowerCase().includes(query)
				|| String(asset.assetId).includes(query))
			.map((asset) => {
				const missing = asset.missing === true;
				const row = el("div", {
					style: {
						display: "flex",
						alignItems: "center",
						gap: "6px",
						padding: "4px",
						cursor: "pointer",
						opacity: missing ? "0.5" : "1",
						borderRadius: "4px",
					},
					title: missing ? "Missing on the server" : "Click to copy the asset id",
					onclick: async () => {
						const ok = await copyText(String(asset.assetId));
						status.textContent = ok ? `Copied ${asset.assetId}` : `Copy failed for ${asset.assetId}`;
					},
				}, [
					el("div", { style: { display: "flex", flexDirection: "column", overflow: "hidden", flex: "1" } }, [
						el("div", { style: { fontSize: "12px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } }, [
							asset.filename || "(unnamed)",
							typeBadge(asset.type),
							missing ? el("span", { style: { color: "#ef4444", fontSize: "10px", marginLeft: "4px" } }, "missing") : null,
						]),
						el("div", { style: { fontSize: "10px", color: "#888", wordBreak: "break-all" } }, String(asset.assetId)),
					]),
					el("button", {
						style: { ...BUTTON_STYLE, padding: "2px 6px", fontSize: "10px" },
						onclick: async (event) => {
							event.stopPropagation();
							await removeAsset(asset);
						},
					}, "Delete"),
				]);
				return row;
			});
		list.replaceChildren(...rows);
		if (!rows.length) {
			list.append(el("div", { style: { padding: "6px", fontSize: "11px", color: "#777" } }, "No assets recorded yet."));
		}
	}

	async function refresh(verify = false) {
		status.textContent = verify ? "Verifying…" : "Loading…";
		try {
			const payload = await fetchJson("/magi2/assets", {
				api_key_name: widgetValue(node, "api_key_name", ""),
				storage_dir: widgetValue(node, "storage_dir", ""),
				verify: verify ? 1 : 0,
			});
			assets = payload.items || [];
			renderList();
			status.textContent = `${assets.length} asset(s).`;
		} catch (error) {
			assets = [];
			renderList();
			status.textContent = `Asset list failed: ${error.message}`;
		}
	}

	async function upload() {
		const files = Array.from(fileInput.files || []);
		if (!files.length) {
			status.textContent = "Choose one or more files first.";
			return;
		}
		// Serial upload: upload is non-idempotent and the endpoint allows only
		// 20 requests per minute, so a serial loop cannot trip the limit and a
		// failure on one file does not affect the rest.
		for (let index = 0; index < files.length; index += 1) {
			const file = files[index];
			status.textContent = `Uploading ${index + 1}/${files.length}: ${file.name}…`;
			try {
				const form = new FormData();
				form.append("file", file, file.name);
				const query = new URLSearchParams({
					api_key_name: widgetValue(node, "api_key_name", ""),
					storage_dir: widgetValue(node, "storage_dir", ""),
				});
				const response = await api.fetchApi(`/magi2/assets/upload?${query}`, { method: "POST", body: form });
				const payload = await response.json().catch(() => ({}));
				if (payload?.error) throw new Error(payload.error);
				if (!response.ok) throw new Error(`HTTP ${response.status}`);
			} catch (error) {
				status.textContent = `Upload failed for ${file.name}: ${error.message}`;
				await refresh(false);
				return;
			}
		}
		fileInput.value = "";
		status.textContent = `Uploaded ${files.length} file(s).`;
		await refresh(false);
	}

	async function removeAsset(asset) {
		status.textContent = `Deleting ${asset.assetId}…`;
		try {
			const query = new URLSearchParams({
				api_key_name: widgetValue(node, "api_key_name", ""),
				storage_dir: widgetValue(node, "storage_dir", ""),
			});
			const response = await api.fetchApi(`/magi2/assets/${asset.assetId}?${query}`, { method: "DELETE" });
			const payload = await response.json().catch(() => ({}));
			if (payload?.error) throw new Error(payload.error);
			if (!response.ok) throw new Error(`HTTP ${response.status}`);
			status.textContent = `Deleted ${asset.assetId}.`;
		} catch (error) {
			status.textContent = `Delete failed: ${error.message}`;
		}
		await refresh(false);
	}

	uploadButton.addEventListener("click", upload);
	verifyButton.addEventListener("click", () => refresh(true));
	search.addEventListener("input", debounce(renderList, 150));

	// Re-fetch when the credential or storage directory changes.
	for (const name of ["api_key_name", "storage_dir"]) {
		const widget = node.widgets?.find((w) => w.name === name);
		if (!widget) continue;
		const original = widget.callback;
		widget.callback = function (...args) {
			const result = original?.apply(this, args);
			refresh(false);
			return result;
		};
	}

	refresh(false);
	return container;
}

app.registerExtension({
	name: "magi2.asset",
	async beforeRegisterNodeDef(nodeType, nodeData) {
		if (nodeData.name !== NODE_NAME) return;
		const onNodeCreated = nodeType.prototype.onNodeCreated;
		nodeType.prototype.onNodeCreated = function () {
			const result = onNodeCreated?.apply(this, arguments);
			this.addDOMWidget("magi2_asset_picker", "div", buildPicker(this), {
				serialize: false,
				hideOnZoom: false,
			});
			return result;
		};
	},
});
