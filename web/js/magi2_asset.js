// Asset manager for the Magi2 Asset Manager node.
//
// The Sand AI API has no asset list endpoint, so the list comes from the local
// ledger. This extension uploads local files (serially, because upload is
// non-idempotent and rate-limited), lists them with a preview, copies an id on
// click, deletes (server + ledger), and verifies existence against the server.
//
// A signed asset URL is valid for 60 minutes. Previews are fetched on open and
// on demand; a record whose URL is still fresh is not re-fetched. Clicking a
// row opens a large preview (image, playable video, or playable audio); if the
// URL has expired, it is re-fetched first.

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

// A signed URL is valid for 60 minutes. Treat it as expired at 60 minutes so a
// click re-fetches before the link can fail.
const URL_TTL_MS = 60 * 60 * 1000;

function urlIsFresh(asset) {
	if (!asset.url || !asset.urlFetchedAt) return false;
	return Date.now() - asset.urlFetchedAt < URL_TTL_MS;
}

function thumbnail(asset, size) {
	const box = {
		width: `${size}px`,
		height: `${size}px`,
		objectFit: "contain",
		borderRadius: "4px",
		background: "#ffffff",
		flex: "0 0 auto",
	};
	if (asset.type === "image" && asset.url) {
		return el("img", { src: asset.url, style: box, loading: "lazy" });
	}
	if (asset.type === "video" && asset.url) {
		return el("video", { src: asset.url, style: box, muted: "", preload: "metadata", playsinline: "" });
	}
	return el("div", {
		style: { ...box, display: "flex", alignItems: "center", justifyContent: "center", color: "#333", fontSize: `${Math.round(size / 2)}px` },
	}, "♪");
}

function buildPicker(node) {
	const container = el("div", {
		style: { display: "flex", flexDirection: "column", gap: "6px", padding: "4px", width: "100%" },
	});

	// The native file input cannot be styled, so it is hidden and a styled
	// button triggers it.
	const fileInput = el("input", { type: "file", multiple: "", style: { display: "none" } });
	const chooseButton = el("button", { style: BUTTON_STYLE }, "Choose Files");
	chooseButton.addEventListener("click", () => fileInput.click());

	const uploadButton = el("button", { style: BUTTON_STYLE }, "Upload selected");
	const verifyButton = el("button", { style: BUTTON_STYLE }, "Verify against server");

	const forceLabel = el("label", { style: { fontSize: "11px", color: "#aaa", display: "flex", alignItems: "center", gap: "4px" } }, [
		el("input", { type: "checkbox" }),
		"Force upload (ignore same-name check)",
	]);
	const forceCheckbox = forceLabel.querySelector("input");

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

	container.append(fileInput, el("div", { style: { display: "flex", gap: "6px" } }, [chooseButton, uploadButton, verifyButton]), forceLabel, search, list, status);

	let assets = [];

	function renderList() {
		const query = search.value.trim().toLowerCase();
		const rows = assets
			.filter((asset) => !query
				|| (asset.filename || "").toLowerCase().includes(query)
				|| String(asset.assetId).includes(query))
			.map((asset) => {
				const missing = asset.missing === true;
				const expiring = asset.url && !urlIsFresh(asset);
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
					title: missing ? "Missing on the server" : "Click to preview; use the id button to copy",
					onclick: () => openPreview(asset),
				}, [
					thumbnail(asset, 48),
					el("div", { style: { display: "flex", flexDirection: "column", overflow: "hidden", flex: "1" } }, [
						el("div", { style: { fontSize: "12px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" } }, [
							asset.filename || "(unnamed)",
							typeBadge(asset.type),
							missing ? el("span", { style: { color: "#ef4444", fontSize: "10px", marginLeft: "4px" } }, "missing") : null,
							expiring ? el("span", { style: { color: "#f59e0b", fontSize: "10px", marginLeft: "4px" }, title: "Preview link expired; clicking re-fetches it" }, "stale") : null,
						]),
						el("div", { style: { fontSize: "10px", color: "#888", wordBreak: "break-all" } }, String(asset.assetId)),
					]),
					el("button", {
						style: { ...BUTTON_STYLE, padding: "2px 6px", fontSize: "10px" },
						title: "Copy the asset id",
						onclick: async (event) => {
							event.stopPropagation();
							const ok = await copyText(String(asset.assetId));
							status.textContent = ok ? `Copied ${asset.assetId}` : `Copy failed for ${asset.assetId}`;
						},
					}, "Copy ID"),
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
		const force = forceCheckbox.checked;
		let uploaded = 0;
		let skipped = 0;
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
					force: force ? 1 : 0,
				});
				const response = await api.fetchApi(`/magi2/assets/upload?${query}`, { method: "POST", body: form });
				const payload = await response.json().catch(() => ({}));
				if (payload?.error) throw new Error(payload.error);
				if (!response.ok) throw new Error(`HTTP ${response.status}`);
				if (payload?.skipped) skipped += 1;
				else uploaded += 1;
			} catch (error) {
				status.textContent = `Upload failed for ${file.name}: ${error.message}`;
				await refresh(false);
				return;
			}
		}
		fileInput.value = "";
		status.textContent = `Uploaded ${uploaded} file(s).` + (skipped ? ` Skipped ${skipped} same-name file(s); tick Force upload to send them.` : "");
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

	async function openPreview(asset) {
		if (asset.missing) {
			status.textContent = `${asset.assetId} is missing on the server.`;
			return;
		}
		let current = asset;
		if (!urlIsFresh(current)) {
			status.textContent = `Refreshing preview for ${asset.assetId}…`;
			try {
				const payload = await fetchJson("/magi2/assets", {
					api_key_name: widgetValue(node, "api_key_name", ""),
					storage_dir: widgetValue(node, "storage_dir", ""),
					verify: 1,
				});
				assets = payload.items || [];
				renderList();
				current = assets.find((a) => String(a.assetId) === String(asset.assetId)) || asset;
			} catch (error) {
				status.textContent = `Preview refresh failed: ${error.message}`;
				return;
			}
			if (current.missing) {
				status.textContent = `${asset.assetId} is missing on the server.`;
				return;
			}
			if (!current.url) {
				status.textContent = `No preview URL for ${asset.assetId}.`;
				return;
			}
		}
		showOverlay(current);
	}

	function showOverlay(asset) {
		const mediaStyle = { maxWidth: "80vw", maxHeight: "70vh", borderRadius: "6px", background: "#000" };
		let media;
		if (asset.type === "video") {
			media = el("video", { src: asset.url, controls: "", autoplay: "", style: mediaStyle });
		} else if (asset.type === "audio") {
			media = el("audio", { src: asset.url, controls: "", autoplay: "", style: { width: "60vw" } });
		} else {
			media = el("img", { src: asset.url, style: mediaStyle });
		}
		const overlay = el("div", {
			style: {
				position: "fixed",
				inset: "0",
				background: "rgba(0,0,0,0.8)",
				display: "flex",
				flexDirection: "column",
				alignItems: "center",
				justifyContent: "center",
				gap: "8px",
				zIndex: "10000",
			},
			onclick: () => overlay.remove(),
		}, [
			media,
			el("div", { style: { color: "#ccc", fontSize: "12px" } }, `${asset.filename || "(unnamed)"} · ${asset.assetId}`),
			el("div", { style: { color: "#888", fontSize: "11px" } }, "Click anywhere to close"),
		]);
		document.body.append(overlay);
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
