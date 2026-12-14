// Shared helpers for the Magi2 frontend extensions.

const { api } = window.comfyAPI?.api ?? {};

/**
 * Fetch JSON from one of this package's backend routes.
 * Throws when the server reports an { error } payload.
 */
export async function fetchJson(path, params = {}) {
	const query = new URLSearchParams();
	for (const [key, value] of Object.entries(params)) {
		if (value !== undefined && value !== null) query.set(key, String(value));
	}
	const url = query.toString() ? `${path}?${query}` : path;
	const response = await api.fetchApi(url);
	const payload = await response.json().catch(() => ({}));
	if (payload?.error) throw new Error(payload.error);
	if (!response.ok) throw new Error(`HTTP ${response.status}`);
	return payload;
}

/** Build an element tree. Props starting with "on" become listeners. */
export function el(tag, props = {}, children = []) {
	const node = document.createElement(tag);
	for (const [key, value] of Object.entries(props)) {
		if (key === "style" && typeof value === "object") {
			Object.assign(node.style, value);
		} else if (key.startsWith("on") && typeof value === "function") {
			node.addEventListener(key.slice(2).toLowerCase(), value);
		} else if (key === "className") {
			node.className = value;
		} else if (value !== undefined && value !== null) {
			node.setAttribute(key, value);
		}
	}
	for (const child of [].concat(children)) {
		if (child == null) continue;
		node.append(typeof child === "string" ? document.createTextNode(child) : child);
	}
	return node;
}

/** Coalesce rapid calls into one trailing invocation. */
export function debounce(fn, wait = 250) {
	let timer = null;
	return (...args) => {
		clearTimeout(timer);
		timer = setTimeout(() => fn(...args), wait);
	};
}

/** Read a widget value from a node by name. */
export function widgetValue(node, name, fallback = undefined) {
	const widget = node.widgets?.find((w) => w.name === name);
	return widget ? widget.value : fallback;
}

/** Write a widget value on a node by name. */
export function setWidgetValue(node, name, value) {
	const widget = node.widgets?.find((w) => w.name === name);
	if (!widget) return;
	widget.value = value;
	if (widget.callback) widget.callback(value, null, node, null);
}

/** Copy text to the clipboard, falling back to a hidden textarea. */
export async function copyText(text) {
	try {
		await navigator.clipboard.writeText(text);
		return true;
	} catch {
		const area = document.createElement("textarea");
		area.value = text;
		area.style.position = "fixed";
		area.style.opacity = "0";
		document.body.append(area);
		area.select();
		const ok = document.execCommand("copy");
		area.remove();
		return ok;
	}
}

/** A small colored type badge. */
export function typeBadge(type) {
	const colors = { image: "#3b82f6", video: "#a855f7", audio: "#10b981" };
	return el("span", {
		style: {
			background: colors[type] || "#6b7280",
			color: "#fff",
			borderRadius: "4px",
			padding: "0 4px",
			fontSize: "10px",
			marginLeft: "4px",
		},
	}, type || "?");
}
