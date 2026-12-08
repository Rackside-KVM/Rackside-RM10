// The notification center in the KVM top bar (kvmd patch 0006): the bell's count and the list, from the
// extras service. PiKVM's window manager opens and closes the menu like its other menus.

const API = "../api/extras/notices";
const EVERY = 60000;
const $ = (id) => document.getElementById(id);

async function call(method, path, body) {
	const opts = {method: method, headers: {}};
	if (body !== undefined) {
		opts.headers["Content-Type"] = "application/json";
		opts.body = JSON.stringify(body);
	}
	const resp = await fetch(API + path, opts);
	if (!resp.ok) {
		throw new Error(`The device answered ${resp.status}`);
	}
	return resp.json();
}

function el(tag, cls, text) {
	const e = document.createElement(tag);
	if (cls) {
		e.className = cls;
	}
	if (text) {
		e.textContent = text;
	}
	return e;
}

function render(items) {
	const count = $("notices-count");
	count.textContent = String(items.length);
	count.classList.toggle("hidden", !items.length);
	$("notices-dropdown").querySelector(".menu-button").setAttribute("aria-label",
		items.length ? `Notifications, ${items.length} new` : "Notifications");
	$("notices-clear").classList.toggle("hidden", !items.length);
	const list = $("notices-list");
	if (!items.length) {
		list.replaceChildren(el("div", "notices-empty", "Nothing new."));
		return;
	}
	list.replaceChildren(...items.map((n) => {
		const row = el("div", "notice");
		const body = el("div", "notice-body");
		body.append(el("div", "notice-title", n.title), el("div", "notice-text", n.text));
		// Only a page of this device: a notice never links elsewhere.
		if (n.link && /^\/[a-z]/.test(n.link)) {
			const a = el("a", "notice-link", n.link_text || "Open");
			a.href = ".." + n.link;
			body.append(a);
		}
		const x = el("button", "notice-x", "×");
		x.type = "button";
		x.setAttribute("aria-label", "Dismiss");
		x.addEventListener("click", () => call("POST", "/dismiss", {id: n.id}).then((d) => render(d.items)).catch(() => null));
		row.append(el("span", "notice-dot" + (n.level === "warn" ? " warn" : "")), body, x);
		return row;
	}));
}

function refresh() {
	call("GET", "").then((d) => render(d.items)).catch(() => null);
}

document.addEventListener("DOMContentLoaded", () => {
	if (!$("notices-dropdown")) {
		return;
	}
	$("notices-clear").addEventListener("click", () => call("POST", "/clear", {}).then((d) => render(d.items)).catch(() => null));
	refresh();
	setInterval(refresh, EVERY);
});
