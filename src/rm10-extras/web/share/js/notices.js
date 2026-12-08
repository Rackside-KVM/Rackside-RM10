// The notification center in the KVM top bar (kvmd patch 0006): the bell's count and the list, from the
// extras service. PiKVM's window manager opens and closes the menu like its other menus.

import {add, lang, t} from "./i18n.js";

// The KVM page is PiKVM's own, in English: only this menu follows the browser's language (i18n.js).
add({
	en: {
		"bell": "Notifications",
		"bell-new": "Notifications, {0} new",
		"empty": "Nothing new.",
		"open": "Open",
		"dismiss": "Dismiss",
		"clear": "Clear all",
		"answered": "The device answered {0}",
	},
	pt: {
		"bell": "Notificações",
		"bell-new": "Notificações ({0})",
		"empty": "Nada de novo.",
		"open": "Abrir",
		"dismiss": "Dispensar",
		"clear": "Limpar tudo",
		"answered": "O aparelho respondeu {0}",
	},
});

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
		throw new Error(t("answered", resp.status));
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
		items.length ? t("bell-new", items.length) : t("bell"));
	$("notices-clear").classList.toggle("hidden", !items.length);
	const list = $("notices-list");
	if (!items.length) {
		list.replaceChildren(el("div", "notices-empty", t("empty")));
		return;
	}
	list.replaceChildren(...items.map((n) => {
		const row = el("div", "notice");
		const body = el("div", "notice-body");
		body.append(el("div", "notice-title", n.title), el("div", "notice-text", n.text));
		// Only a page of this device: a notice never links elsewhere.
		if (n.link && /^\/[a-z]/.test(n.link)) {
			const a = el("a", "notice-link", n.link_text || t("open"));
			a.href = ".." + n.link;
			body.append(a);
		}
		const x = el("button", "notice-x", "×");
		x.type = "button";
		x.setAttribute("aria-label", t("dismiss"));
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
	if (lang !== "en") {
		const bell = $("notices-dropdown").querySelector(".menu-button");
		bell.setAttribute("title", t("bell"));
		bell.setAttribute("aria-label", t("bell"));
		$("notices-dropdown").querySelector(".notices-head b").textContent = t("bell");
		$("notices-clear").textContent = t("clear");
	}
	$("notices-clear").addEventListener("click", () => call("POST", "/clear", {}).then((d) => render(d.items)).catch(() => null));
	refresh();
	setInterval(refresh, EVERY);
});
