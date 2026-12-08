// System page: firmware images, time servers, logs, restart and factory reset.

const API = "../api/extras/system";
const $ = (id) => document.getElementById(id);
let offset = 0; // Device clock minus this computer's, in ms
let zone = "";
let editing = false;

async function call(method, path, body) {
	const opts = {method: method, headers: {}};
	if (body !== undefined) {
		opts.headers["Content-Type"] = "application/json";
		opts.body = JSON.stringify(body);
	}
	const resp = await fetch(`${API}/${path}`, opts);
	if (resp.status === 401) {
		location.href = "../login";
		throw new Error("Not logged in");
	}
	let data = {};
	try {
		data = await resp.json();
	} catch {
		// nginx error pages are not JSON
	}
	if (!resp.ok) {
		throw new Error(data.error || `The device answered ${resp.status}`);
	}
	return data;
}

function showError(text) {
	$("error").hidden = !text;
	$("error").textContent = text || "";
}

function renderFirmware(fw) {
	const box = $("images");
	box.replaceChildren();
	$("failed").hidden = !fw.failed || fw.failed === fw.booted;
	for (const im of fw.slots) {
		if (!im.present) {
			continue;
		}
		const running = (im.slot === fw.booted);
		const row = document.createElement("div");
		row.className = "sy-image" + (running ? " on" : "");
		const text = document.createElement("div");
		const title = document.createElement("div");
		title.className = "net-strong";
		const slot = document.createElement("span");
		slot.className = "sy-slot";
		slot.textContent = im.slot;
		title.append(slot, [im.name, im.build].filter(Boolean).join(" ") || "Unknown version");
		const detail = document.createElement("div");
		detail.className = "net-small";
		if (running) {
			detail.textContent = "Running";
		} else if (im.slot === fw.failed) {
			detail.textContent = "Did not start";
		} else if (im.slot === fw.trial) {
			detail.textContent = "Tried at the next start";
		} else {
			detail.textContent = "The version before";
		}
		text.append(title, detail);
		row.append(text);
		// Going back needs a start from a slot (not the development path), to the other, working image.
		if (!running && (fw.booted === "a" || fw.booted === "b") && im.slot !== fw.failed && im.slot !== fw.trial) {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = "Go back to this version";
			button.addEventListener("click", () => ask("rollback-ask"));
			row.append(button);
		}
		box.append(row);
	}
}

function renderTime(t) {
	offset = t.now * 1000 - Date.now();
	zone = t.zone;
	if (t.synced && t.server_name) {
		$("sync").textContent = `Set from ${t.server_address || t.server_name}` +
			(t.server_address && t.server_address !== t.server_name ? ` (${t.server_name})` : "");
	} else {
		$("sync").textContent = t.synced ? "Set from the network" : "Not set yet: no time server answered";
	}
	$("sync").style.color = t.synced ? "#8fcf9a" : "#e2c08d";
	if (!editing) {
		$("ntp").value = t.servers.join(" ");
	}
	tickClock();
}

function tickClock() {
	const now = new Date(Date.now() + offset);
	let text;
	try {
		const parts = new Intl.DateTimeFormat("sv-SE", {
			timeZone: zone || "UTC", year: "numeric", month: "2-digit", day: "2-digit",
			hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
		}).format(now);
		text = `${parts} ${zone || "UTC"}`;
	} catch {
		text = now.toISOString().replace("T", " ").slice(0, 19) + " UTC";
	}
	$("clock").textContent = text;
}

function ask(id) {
	for (const other of ["rollback-ask", "restart-ask", "reset-ask"]) {
		$(other).hidden = (other !== id);
	}
}

// After a restart or a reset the page cannot reach the device for a while.
function gone(text) {
	ask(null);
	for (const button of document.querySelectorAll("button")) {
		button.disabled = true;
	}
	$("gone").hidden = false;
	$("gone").textContent = text;
}

async function act(path, button, text) {
	button.disabled = true;
	try {
		showError(null);
		await call("POST", path, {});
		gone(text);
	} catch (ex) {
		showError(ex.message);
		button.disabled = false;
	}
}

async function refresh() {
	const state = await call("GET", "state");
	renderFirmware(state.firmware);
	renderTime(state.time);
}

document.addEventListener("DOMContentLoaded", () => {
	for (const cancel of document.querySelectorAll("[data-cancel]")) {
		cancel.addEventListener("click", () => ask(null));
	}
	$("restart").addEventListener("click", () => ask("restart-ask"));
	$("reset").addEventListener("click", () => ask("reset-ask"));
	$("restart-go").addEventListener("click", (ev) => act("restart", ev.currentTarget,
		"Restarting. This page works again in about a minute; reload it then."));
	$("rollback-go").addEventListener("click", (ev) => act("rollback", ev.currentTarget,
		"Restarting into the older version. This page works again in about a minute; reload it then."));
	$("reset-go").addEventListener("click", (ev) => act("factory-reset", ev.currentTarget,
		"Erasing and restarting. In about a minute the web asks for a new password, with a code from the front screen."));
	$("ntp").addEventListener("input", () => editing = true);
	$("ntp-form").addEventListener("submit", async (ev) => {
		ev.preventDefault();
		$("ntp-save").disabled = true;
		try {
			showError(null);
			const servers = $("ntp").value.split(/\s+/).filter(Boolean);
			const state = await call("POST", "ntp", {servers: servers});
			editing = false;
			renderTime(state.time);
		} catch (ex) {
			showError(ex.message);
		} finally {
			$("ntp-save").disabled = false;
		}
	});
	refresh().catch((ex) => showError(ex.message));
	setInterval(tickClock, 1000);
	// The sync state changes slowly; the firmware only on a restart.
	setInterval(() => call("GET", "state").then((s) => renderTime(s.time)).catch(() => null), 30000);
});
