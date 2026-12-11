// Privacy and ports page.

import {init, t} from "../share/js/i18n.js";
import TEXT from "./text.js";
init(TEXT);

const API = "../api/extras/privacy";
const $ = (id) => document.getElementById(id);
let busy = false;

async function call(method, path, body) {
	const opts = {method: method, headers: {}};
	if (body !== undefined) {
		opts.headers["Content-Type"] = "application/json";
		opts.body = JSON.stringify(body);
	}
	const resp = await fetch(`${API}/${path}`, opts);
	if (resp.status === 401) {
		location.href = "../login";
		throw new Error(t("not-logged"));
	}
	let data = {};
	try {
		data = await resp.json();
	} catch {
		// nginx error pages are not JSON
	}
	if (!resp.ok) {
		throw new Error(data.error || t("answered", resp.status));
	}
	return data;
}

function showError(text) {
	$("error").hidden = !text;
	$("error").textContent = text || "";
}

function render(state) {
	const hdmi = state.hdmi;
	for (const input of document.querySelectorAll("input[name=privacy]")) {
		input.checked = (Number(input.value) === hdmi.mode);
		input.closest("label").classList.toggle("on", input.checked);
	}
	let now = hdmi.open ? t("now-open") : t("now-dark");
	if (hdmi.mode === 3) {
		now += hdmi.watched ? t("watched") : t("not-watched");
	}
	$("hdmi-now").textContent = now;

	renderSsh(state.ssh);
	const serial = state.serial;
	const sw = $("serial");
	sw.setAttribute("aria-checked", String(serial.on));
	sw.disabled = serial.forced || (!serial.on && !serial.root_password);
	$("serial-title").textContent = serial.on ? t("on") : t("off");
	if (serial.forced) {
		$("serial-detail").textContent = t("forced");
	} else if (!serial.on && !serial.root_password) {
		$("serial-detail").textContent = t("need-root");
	} else if (serial.on) {
		$("serial-detail").textContent = t("serial-as");
	} else {
		$("serial-detail").textContent = t("serial-none");
	}
}

// SSH: the switch, and the keys list redrawn only when it changed (the page reads the state every 3 s).
let shownKeys = "";
function renderSsh(ssh) {
	const sw = $("ssh");
	sw.setAttribute("aria-checked", String(ssh.on));
	sw.disabled = ssh.forced || (!ssh.on && !ssh.has_keys);
	$("ssh-title").textContent = ssh.on ? t("on") : t("off");
	$("ssh-detail").textContent = ssh.forced ? t("ssh-forced")
		: (!ssh.has_keys ? t("ssh-need-key") : (ssh.on ? t("ssh-on") : t("ssh-off")));
	const now = JSON.stringify(ssh.keys);
	if (now === shownKeys) {
		return;
	}
	shownKeys = now;
	const list = $("ssh-keys");
	list.replaceChildren();
	if (!ssh.keys.length) {
		const empty = document.createElement("div");
		empty.className = "net-empty";
		empty.textContent = t("keys-none");
		list.append(empty);
	}
	for (const key of ssh.keys) {
		const row = document.createElement("div");
		row.className = "net-row pv-key";
		const name = document.createElement("div");
		name.className = "net-name";
		const strong = document.createElement("div");
		strong.className = "net-strong";
		strong.textContent = key.comment || t("key-no-comment");
		const small = document.createElement("div");
		small.className = "net-small";
		small.textContent = `${key.type} · ${key.fp}`;
		name.append(strong, small);
		const remove = document.createElement("button");
		remove.type = "button";
		remove.textContent = t("key-remove");
		remove.setAttribute("aria-label", t("key-remove-label", key.comment || key.fp));
		remove.addEventListener("click", () => sshKeys({remove: key.fp}, remove));
		row.append(name, remove);
		list.append(row);
	}
}

async function sshKeys(body, button) {
	busy = true;
	button.disabled = true;
	try {
		showError(null);
		renderSsh(await call("POST", "ssh/keys", body));
		if (body.add !== undefined) {
			$("ssh-key").value = "";
		}
	} catch (ex) {
		showError(ex.message);
	} finally {
		button.disabled = false;
		busy = false;
	}
}

// The front screen's PIN: read when the page opens and after a removal (each read is a root helper call).
function renderPin(pin) {
	$("pin-title").textContent = pin.on ? t("pin-set") : t("pin-none");
	$("pin-detail").textContent = pin.on
		? t("pin-set-text")
		: t("pin-none-text");
	$("pin-remove").hidden = !pin.on;
}

// Two-factor login. mode: off, setup (the QR and the code field are open), confirm-off, on. The setup panel
// is never redrawn from a read of the state, and the key lives in the page only while it is open.
const SVG = "http://www.w3.org/2000/svg";
let tfMode = "unknown";  // Until the first read answers
let tfId = "";
let tfClockSynced = true;

function qrSvg(rows) {
	const size = rows.length;
	const quiet = 4;
	let d = "";
	rows.forEach((row, y) => {
		for (const run of row.matchAll(/1+/g)) {
			d += `M${run.index + quiet} ${y + quiet}h${run[0].length}v1h-${run[0].length}z`;
		}
	});
	const svg = document.createElementNS(SVG, "svg");
	svg.setAttribute("viewBox", `0 0 ${size + 2 * quiet} ${size + 2 * quiet}`);
	svg.setAttribute("role", "img");
	svg.setAttribute("aria-label", t("tf-qr"));
	svg.setAttribute("shape-rendering", "crispEdges");
	const back = document.createElementNS(SVG, "rect");
	back.setAttribute("width", String(size + 2 * quiet));
	back.setAttribute("height", String(size + 2 * quiet));
	back.setAttribute("fill", "#fff");
	const path = document.createElementNS(SVG, "path");
	path.setAttribute("d", d);
	path.setAttribute("fill", "#000");
	svg.append(back, path);
	return svg;
}

function showTwofa() {
	const on = (tfMode === "on" || tfMode === "confirm-off");
	const known = (tfMode !== "unknown");
	$("tf-title").textContent = !known ? "\u2026" : (on ? t("on") : t("off"));
	$("tf-detail").textContent = !known ? "" : (on ? t("tf-on-text") : (tfMode === "setup" ? t("tf-setting-text") : t("tf-off-text")));
	$("tf-start").hidden = (tfMode !== "off");
	$("tf-ask-off").hidden = (tfMode !== "on");
	$("tf-confirm-off").hidden = (tfMode !== "confirm-off");
	$("tf-setup").hidden = (tfMode !== "setup");
	$("tf-clock").textContent = !known ? "" : tfClockSynced ? t("tf-clock-ok") : t("tf-clock-bad");
}

// Two-factor errors stay in their section until the next two-factor action: the 3 s read of the page's
// state clears the banner above, not this.
function showTwofaError(text) {
	$("tf-error").hidden = !text;
	$("tf-error").textContent = text || "";
}

function closeSetup() {
	tfId = "";
	$("tf-qr").replaceChildren();
	$("tf-key").textContent = "";
	$("tf-code").value = "";
	$("tf-wrong").hidden = true;
}

function renderTwofa(state) {
	tfClockSynced = state.clock_synced;
	if (tfMode !== "setup") {
		tfMode = state.on ? (tfMode === "confirm-off" ? "confirm-off" : "on") : "off";
	} else if (state.on) {
		closeSetup();
		tfMode = "on";
	}
	showTwofa();
}

async function readTwofa() {
	renderTwofa(await call("GET", "twofa"));
}

async function twofaAction(button, action) {
	busy = true;
	button.disabled = true;
	try {
		showTwofaError(null);
		await action();
	} catch (ex) {
		showTwofaError(ex.message);
		await readTwofa().catch(() => null);
	} finally {
		button.disabled = false;
		busy = false;
	}
}

async function refresh() {
	render(await call("GET", "state"));
}

async function tick() {
	try {
		if (!busy) {
			await refresh();
			showError(null);
		}
	} catch (ex) {
		showError(t("retrying", ex.message));
	}
	if (tfMode === "unknown") {  // The first two-factor read failed: try again, the setup panel is not open
		try {
			await readTwofa();
			showTwofaError(null);
		} catch {
			// The error stays where the first try put it
		}
	}
	setTimeout(tick, 3000);
}

document.addEventListener("DOMContentLoaded", () => {
	$("modes").addEventListener("change", async (ev) => {
		busy = true;
		const inputs = document.querySelectorAll("input[name=privacy]");
		inputs.forEach((i) => i.disabled = true);
		try {
			showError(null);
			await call("POST", "hdmi", {mode: Number(ev.target.value)});
			await refresh();
		} catch (ex) {
			showError(ex.message);
			await refresh().catch(() => null);
		} finally {
			inputs.forEach((i) => i.disabled = false);
			busy = false;
		}
	});
	$("serial").addEventListener("click", async (ev) => {
		const sw = ev.currentTarget;
		const on = (sw.getAttribute("aria-checked") !== "true");
		busy = true;
		sw.disabled = true;
		$("serial-title").textContent = on ? t("turning-on") : t("turning-off");
		$("serial-detail").textContent = t("reconnect");
		try {
			showError(null);
			await call("POST", "serial", {on: on});
		} catch (ex) {
			showError(ex.message);
		} finally {
			busy = false;
			await refresh().catch(() => null);
		}
	});
	$("ssh").addEventListener("click", async (ev) => {
		const sw = ev.currentTarget;
		const on = (sw.getAttribute("aria-checked") !== "true");
		busy = true;
		sw.disabled = true;
		$("ssh-title").textContent = on ? t("turning-on") : t("turning-off");
		try {
			showError(null);
			renderSsh(await call("POST", "ssh", {on: on}));
		} catch (ex) {
			showError(ex.message);
		} finally {
			busy = false;
			await refresh().catch(() => null);
		}
	});
	$("ssh-add").addEventListener("submit", (ev) => {
		ev.preventDefault();
		const key = $("ssh-key").value.trim();
		if (key) {
			sshKeys({add: key}, $("ssh-add-button"));
		}
	});
	$("pin-remove").addEventListener("click", async (ev) => {
		const button = ev.currentTarget;
		button.disabled = true;
		try {
			showError(null);
			renderPin(await call("POST", "screen-pin", {on: false}));
		} catch (ex) {
			showError(ex.message);
		} finally {
			button.disabled = false;
		}
	});
	$("tf-start").addEventListener("click", (ev) => twofaAction(ev.currentTarget, async () => {
		const setup = await call("POST", "twofa/start", {});
		tfId = setup.id;
		$("tf-qr").replaceChildren(qrSvg(setup.qr));
		$("tf-key").textContent = setup.secret.match(/.{1,4}/g).join(" ");
		$("tf-as").textContent = `${setup.name} (${setup.issuer})`;
		$("tf-code").value = "";
		$("tf-wrong").hidden = true;
		tfMode = "setup";
		showTwofa();
		$("tf-code").focus();
	}));
	$("tf-cancel").addEventListener("click", () => {
		showTwofaError(null);
		closeSetup();
		tfMode = "off";
		showTwofa();
	});
	$("tf-form").addEventListener("submit", (ev) => {
		ev.preventDefault();
		const code = $("tf-code").value.replace(/\s+/g, "");
		if (!code) {
			return;
		}
		twofaAction($("tf-check"), async () => {
			let answer;
			try {
				answer = await call("POST", "twofa/confirm", {code: code, id: tfId});
			} catch (ex) {
				if (ex.message.startsWith("Start again")) {  // Expired, or another tab started again
					closeSetup();
					tfMode = "off";
					throw new Error(t("tf-ended"));
				}
				throw ex;
			}
			if (answer.wrong) {
				// Emptied first and filled a frame later, so a second wrong code is announced again
				const wrong = $("tf-wrong");
				const text = t("tf-wrong");
				wrong.textContent = "";
				wrong.hidden = false;
				requestAnimationFrame(() => {
					wrong.textContent = text;
				});
				$("tf-code").select();
				return;
			}
			closeSetup();
			tfMode = "on";
			await readTwofa();
		});
	});
	$("tf-ask-off").addEventListener("click", () => {
		showTwofaError(null);
		tfMode = "confirm-off";
		showTwofa();
	});
	$("tf-keep").addEventListener("click", () => {
		showTwofaError(null);
		tfMode = "on";
		showTwofa();
	});
	$("tf-off").addEventListener("click", (ev) => twofaAction(ev.currentTarget, async () => {
		await call("POST", "twofa/off", {});
		tfMode = "off";
		await readTwofa();
	}));
	showTwofa();
	readTwofa().catch((ex) => showTwofaError(ex.message));
	call("GET", "screen-pin").then(renderPin).catch((ex) => showError(ex.message));
	tick();
});
