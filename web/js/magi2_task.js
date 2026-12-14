// Task history for the Magi2 Task History node.
//
// The Sand AI API has no task list endpoint, so the list comes from the local
// ledger. This extension lists successful tasks with their resolution,
// duration, status, and creation time; hovering a row shows full details, and
// clicking a row queries the task live and plays its video. A task that has
// passed its retention window returns 404 and is marked expired.

import { app } from "../../../scripts/app.js";
import { copyText, el, fetchJson, widgetValue } from "./magi2_common.js";

const NODE_NAME = "Magi2_TaskHistory";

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

const STATUS_COLORS = {
	succeeded: "#10b981",
	failed: "#ef4444",
	canceled: "#6b7280",
};

function badge(status) {
	return el("span", {
		style: {
			background: STATUS_COLORS[status] || "#6b7280",
			color: "#fff",
			borderRadius: "4px",
			padding: "0 5px",
			fontSize: "10px",
			fontWeight: "600",
		},
	}, status || "?");
}

function detailRow(label, value) {
	if (value === undefined || value === null || value === "") return null;
	return el("div", { style: { fontSize: "11px", color: "#ccc", wordBreak: "break-all" } }, [
		el("span", { style: { color: "#888" } }, `${label}: `),
		String(value),
	]);
}

function shortTime(value) {
	if (!value) return "";
	return String(value).replace("T", " ").replace(/\.\d+Z?$/, "").replace(/Z$/, "");
}

function buildHistory(node) {
	const container = el("div", {
		style: { display: "flex", flexDirection: "column", gap: "6px", padding: "4px", width: "100%" },
	});

	const refreshButton = el("button", {
		style: { ...BUTTON_STYLE, alignSelf: "flex-start" },
	}, "Refresh");

	const list = el("div", {
		style: {
			display: "flex",
			flexDirection: "column",
			gap: "2px",
			maxHeight: "300px",
			overflowY: "auto",
			border: "1px solid #333",
			borderRadius: "4px",
		},
	});

	const status = el("div", {
		style: { fontSize: "11px", color: "#aaa", minHeight: "14px" },
	});

	container.append(refreshButton, list, status);

	let tasks = [];

	function renderList() {
		const rows = tasks.map((task) => {
			const expired = task.expired === true;
			const details = el("div", {
				style: {
					display: "none",
					flexDirection: "column",
					gap: "1px",
					padding: "4px 6px",
					background: "#1a1a1a",
					borderRadius: "4px",
				},
			}, [
				detailRow("prompt", task.prompt),
				detailRow("model", task.model),
				detailRow("duration", task.duration),
				detailRow("aspectRatio", task.aspectRatio),
				detailRow("resolution", task.resolution),
				detailRow("seed", task.seed),
				detailRow("width", task.width),
				detailRow("height", task.height),
				detailRow("videoUrl", task.videoUrl),
				detailRow("urlExpiresAt", task.urlExpiresAt),
				detailRow("createdAt", task.createdAt),
			]);

			const row = el("div", {
				style: {
					display: "flex",
					flexDirection: "column",
					gap: "2px",
					padding: "4px",
					cursor: expired ? "default" : "pointer",
					opacity: expired ? "0.5" : "1",
					borderRadius: "4px",
				},
				title: expired ? "Task expired; the server no longer returns it" : "Click to query and play the video",
				onclick: () => { if (!expired) playTask(task); },
				onmouseenter: () => { details.style.display = "flex"; },
				onmouseleave: () => { details.style.display = "none"; },
			}, [
				el("div", { style: { display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" } }, [
					el("span", { style: { fontSize: "12px", fontFamily: "monospace" } }, String(task.taskId)),
					badge(task.status),
					task.resolution ? el("span", { style: { fontSize: "10px", color: "#aaa" } }, task.resolution) : null,
					task.duration ? el("span", { style: { fontSize: "10px", color: "#aaa" } }, `${task.duration}s`) : null,
					el("span", { style: { fontSize: "10px", color: "#888" } }, shortTime(task.createdAt)),
					expired ? el("span", { style: { color: "#ef4444", fontSize: "10px" } }, "expired") : null,
					el("button", {
						style: { ...BUTTON_STYLE, padding: "2px 6px", fontSize: "10px", marginLeft: "auto" },
						title: "Copy the task id",
						onclick: async (event) => {
							event.stopPropagation();
							const ok = await copyText(String(task.taskId));
							status.textContent = ok ? `Copied ${task.taskId}` : `Copy failed for ${task.taskId}`;
						},
					}, "Copy ID"),
					el("button", {
						style: { ...BUTTON_STYLE, padding: "2px 6px", fontSize: "10px" },
						title: "Copy the prompt",
						onclick: async (event) => {
							event.stopPropagation();
							const ok = await copyText(String(task.prompt || ""));
							status.textContent = ok ? "Copied prompt" : "Copy failed for prompt";
						},
					}, "Copy Prompt"),
				]),
				details,
			]);
			return row;
		});
		list.replaceChildren(...rows);
		if (!rows.length) {
			list.append(el("div", { style: { padding: "6px", fontSize: "11px", color: "#777" } }, "No tasks recorded yet."));
		}
	}

	async function refresh() {
		status.textContent = "Loading…";
		try {
			const payload = await fetchJson("/magi2/tasks", {
				storage_dir: widgetValue(node, "storage_dir", ""),
			});
			tasks = (payload.items || []).slice().reverse();
			renderList();
			status.textContent = `${tasks.length} task(s).`;
		} catch (error) {
			tasks = [];
			renderList();
			status.textContent = `Task list failed: ${error.message}`;
		}
	}

	async function playTask(task) {
		status.textContent = `Querying ${task.taskId}…`;
		try {
			const payload = await fetchJson(`/magi2/tasks/${task.taskId}/refresh`, {
				api_key_name: widgetValue(node, "api_key_name", ""),
				storage_dir: widgetValue(node, "storage_dir", ""),
			});
			const record = payload.item || {};
			if (record.expired) {
				status.textContent = `${task.taskId} has expired; the server no longer returns it.`;
				await refresh();
				return;
			}
			if (!record.videoUrl) {
				status.textContent = `${task.taskId} has no video URL (status: ${record.status || "unknown"}).`;
				await refresh();
				return;
			}
			status.textContent = `Playing ${task.taskId}.`;
			showOverlay(record);
			await refresh();
		} catch (error) {
			status.textContent = `Query failed: ${error.message}`;
		}
	}

	function showOverlay(record) {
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
			el("video", { src: record.videoUrl, controls: "", autoplay: "", style: { maxWidth: "80vw", maxHeight: "70vh", borderRadius: "6px", background: "#000" } }),
			el("div", { style: { color: "#ccc", fontSize: "12px" } }, `${record.taskId} · ${record.resolution || ""} · ${record.duration || ""}s`),
			el("div", { style: { color: "#888", fontSize: "11px" } }, "Click anywhere to close"),
		]);
		document.body.append(overlay);
	}

	refreshButton.addEventListener("click", refresh);

	for (const name of ["api_key_name", "storage_dir"]) {
		const widget = node.widgets?.find((w) => w.name === name);
		if (!widget) continue;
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
	name: "magi2.task",
	async beforeRegisterNodeDef(nodeType, nodeData) {
		if (nodeData.name !== NODE_NAME) return;
		const onNodeCreated = nodeType.prototype.onNodeCreated;
		nodeType.prototype.onNodeCreated = function () {
			const result = onNodeCreated?.apply(this, arguments);
			this.addDOMWidget("magi2_task_history", "div", buildHistory(this), {
				serialize: false,
				hideOnZoom: false,
			});
			return result;
		};
	},
});
