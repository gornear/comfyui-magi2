// Task history for the Magi2 Task History node.
//
// The Sand AI API has no task list endpoint, so the list comes from the local
// ledger. This extension lists successful tasks, shows details on hover, and
// copies the task id on click.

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
				detailRow("videoUrl", task.videoUrl),
				detailRow("urlExpiresAt", task.urlExpiresAt),
				detailRow("createdAt", task.createdAt),
			]);

			const row = el("div", {
				style: { display: "flex", flexDirection: "column", gap: "2px", padding: "4px", cursor: "pointer", borderRadius: "4px" },
				title: "Click to copy the task id",
				onclick: async () => {
					const ok = await copyText(String(task.taskId));
					status.textContent = ok ? `Copied ${task.taskId}` : `Copy failed for ${task.taskId}`;
				},
				onmouseenter: () => { details.style.display = "flex"; },
				onmouseleave: () => { details.style.display = "none"; },
			}, [
				el("div", { style: { display: "flex", alignItems: "center", gap: "6px" } }, [
					el("span", { style: { fontSize: "12px", fontFamily: "monospace" } }, String(task.taskId)),
					badge(task.status),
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

	refreshButton.addEventListener("click", refresh);

	const widget = node.widgets?.find((w) => w.name === "storage_dir");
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
