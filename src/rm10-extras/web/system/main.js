// System page: firmware images, updates, time servers, logs, restart and factory reset.

const API = "../api/extras/system";
const UP = "../api/extras/update";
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
	const resp = await fetch(path.startsWith("../") ? path : `${API}/${path}`, opts);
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
	// A restart now would boot the older image back (the update is not confirmed yet): the helper refuses it too.
	// (The poll draws this again: a button is only enabled again when no action is under way.)
	for (const id of ["restart", "up-restart", "reset", "reset-go"]) {
		$(id).disabled = !!fw.restart_refused || acting;
	}
	for (const id of ["restart-note", "reset-note"]) {
		$(id).hidden = !fw.restart_refused;
		$(id).textContent = fw.restart_refused || "";
	}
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
		title.append(slot, [im.name, im.version || im.build].filter(Boolean).join(" ") || "Unknown version");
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
		if (im.version && im.build) {
			detail.textContent += ` · build ${im.build}`;
		}
		text.append(title, detail);
		row.append(text);
		// Going back needs a start from a slot (not the development path), to the other, working image.
		if (im.rollback_refused) {
			detail.textContent += ` · cannot go back here: ${im.rollback_refused}`;
		} else if (!running && (fw.booted === "a" || fw.booted === "b") && im.slot !== fw.failed && im.slot !== fw.trial) {
			const button = document.createElement("button");
			button.type = "button";
			button.textContent = "Go back to this version";
			button.addEventListener("click", () => ask("rollback-ask"));
			row.append(button);
		}
		box.append(row);
	}
}

function renderTime(time) {
	offset = time.now * 1000 - Date.now();
	zone = time.zone;
	if (time.synced && time.server_name) {
		$("sync").textContent = `Set from ${time.server_address || time.server_name}` +
			(time.server_address && time.server_address !== time.server_name ? ` (${time.server_name})` : "");
	} else {
		$("sync").textContent = time.synced ? "Set from the network" : "Not set yet: no time server answered";
	}
	$("sync").style.color = time.synced ? "#8fcf9a" : "#e2c08d";
	if (!editing) {
		$("ntp").value = time.servers.join(" ");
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

let acting = false; // A restart, rollback or reset was asked for: the poll must not enable its buttons again

async function act(path, button, text) {
	acting = true;
	button.disabled = true;
	try {
		showError(null);
		await call("POST", path, {});
		gone(text);
	} catch (ex) {
		showError(ex.message);
		acting = false;
		button.disabled = false;
	}
}

// ---- Updates ----

const BUSY = ["downloading", "uploading", "verifying", "installing"];
const UP_BOXES = ["up-idle", "up-available", "up-busy", "up-unsigned", "up-ready", "up-installed", "up-error"];
let upPoll = null;
let autoInstall = false; // "Download and install": a verified download installs without a second click

function since(seconds) {
	const m = Math.round((Date.now() / 1000 - seconds) / 60);
	if (m < 1) {
		return "just now";
	}
	if (m < 60) {
		return `${m} min ago`;
	}
	const h = Math.round(m / 60);
	return h < 36 ? `${h} h ago` : `${Math.round(h / 24)} days ago`;
}

function upShow(id) {
	for (const box of UP_BOXES) {
		$(box).hidden = (box !== id);
	}
}

function renderUpdate(s) {
	const job = s.job || {state: "idle"};
	const name = s.current.name || "The system";
	$("up-auto").checked = s.auto;
	$("up-token").placeholder = s.token ? "Saved (type a new one to replace it, or save empty to remove)" : "github_pat_...";
	if (BUSY.includes(job.state)) {
		upShow("up-busy");
		const what = {
			downloading: `Downloading ${job.version || ""}`.trim(), uploading: "Sending the file to the device",
			verifying: "Checking the signature", installing: "Installing in the other copy",
		}[job.state];
		const pct = job.state === "installing" || job.state === "verifying" ? 100 : (job.pct || 0);
		$("up-busy-text").textContent = what;
		$("up-pct").textContent = `${pct}%`;
		$("up-bar").setAttribute("aria-valuenow", pct);
		$("up-bar-fill").style.width = `${pct}%`;
		if (!upPoll) {
			upPoll = setInterval(() => call("GET", `${UP}/state`).then(renderUpdate).catch(() => null), 1000);
		}
		return;
	}
	clearInterval(upPoll);
	upPoll = null;
	if (job.state === "ready" && job.signed) {
		$("up-ready-text").textContent = `${name} ${job.version} is verified`;
		upShow("up-ready");
		if (autoInstall) {
			autoInstall = false;
			install(false);
		}
	} else if (job.state === "ready") {
		autoInstall = false;
		$("up-unsigned-what").textContent = job.source === "file" ? "This file is not signed by the project." :
			"This release is not signed by the project.";
		$("up-unsigned-why").textContent = job.why ? `(${job.why}.)` : "";
		$("up-trust").checked = false;
		$("up-install-anyway").disabled = true;
		upShow("up-unsigned");
	} else if (job.state === "installed") {
		$("up-installed-text").textContent = job.version ? `${name} ${job.version} is installed` : "The new version is installed";
		upShow("up-installed");
	} else if (job.state === "error") {
		autoInstall = false;
		$("up-error-text").textContent = job.error;
		upShow("up-error");
	} else if (s.available) {
		const a = s.available;
		$("up-new").textContent = `${name} ${a.version} is available`;
		$("up-new-badge").className = "sy-badge " + (a.signed ? "ok" : "warn");
		$("up-new-badge").textContent = a.signed ? "✓ Signed" : "Not signed";
		const size = a.image ? ` \u00b7 ${Math.round(a.image.size / 1048576)} MB` : " · no image in this release";
		$("up-new-info").textContent = (a.published_at ? `Released ${since(Date.parse(a.published_at) / 1000)}` : "") + size;
		$("up-notes").replaceChildren(...(a.notes || []).map((n) => {
			const li = document.createElement("li");
			li.textContent = n;
			return li;
		}));
		$("up-link").href = a.url || "#";
		$("up-link").hidden = !a.url;
		$("up-download").disabled = !a.image;
		upShow("up-available");
	} else {
		$("up-title").textContent = s.checked_at && !s.check_error ? "This is the latest version" :
			(s.check_error ? "Could not check for updates" : "Not checked yet");
		const where = s.repo ? ` on github.com/${s.repo}` : "";
		$("up-checked").textContent = s.check_error ? s.check_error :
			(s.checked_at ? `Checked ${since(s.checked_at)}${where}` : `Releases come from github.com/${s.repo || "?"}`);
		$("up-checked").classList.toggle("sy-red", !!s.check_error);
		upShow("up-idle");
	}
}

async function upAct(path, body, button) {
	if (button) {
		button.disabled = true;
	}
	try {
		showError(null);
		renderUpdate(await call("POST", `${UP}/${path}`, body));
	} catch (ex) {
		showError(ex.message);
	} finally {
		if (button) {
			button.disabled = false;
		}
	}
}

function install(unsigned) {
	return upAct("install", {unsigned: unsigned}, null);
}

// fetch cannot report an upload's progress; XMLHttpRequest can.
function upload(file) {
	showError(null);
	if (!file.name.endsWith(".squashfs")) {
		showError("Pick a system image: a .squashfs file from a release.");
		return;
	}
	const xhr = new XMLHttpRequest();
	xhr.open("POST", `${UP}/upload`);
	xhr.setRequestHeader("Content-Type", "application/octet-stream");
	xhr.upload.addEventListener("progress", (ev) => {
		if (ev.lengthComputable) {
			const pct = Math.floor(ev.loaded * 100 / ev.total);
			renderUpdate({current: {}, job: {state: "uploading", pct: pct}, auto: $("up-auto").checked, token: false});
		}
	});
	xhr.addEventListener("load", () => {
		if (xhr.status === 401) {
			location.href = "../login";
			return;
		}
		let data = {};
		try {
			data = JSON.parse(xhr.responseText);
		} catch {
			// nginx error page
		}
		if (xhr.status >= 400) {
			showError(data.error || `The device answered ${xhr.status}`);
			call("GET", `${UP}/state`).then(renderUpdate).catch(() => null);
		} else {
			renderUpdate(data);
		}
	});
	xhr.addEventListener("error", () => showError("The upload stopped: the device could not be reached"));
	xhr.send(file);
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
	$("up-check").addEventListener("click", (ev) => upAct("check", {}, ev.currentTarget));
	$("up-download").addEventListener("click", (ev) => {
		autoInstall = true;
		upAct("download", {}, ev.currentTarget);
	});
	$("up-install").addEventListener("click", () => install(false));
	$("up-trust").addEventListener("change", () => $("up-install-anyway").disabled = !$("up-trust").checked);
	$("up-install-anyway").addEventListener("click", () => install(true));
	for (const b of document.querySelectorAll(".up-discard")) {
		b.addEventListener("click", (ev) => upAct("discard", {}, ev.currentTarget));
	}
	$("up-restart").addEventListener("click", (ev) => act("restart", ev.currentTarget,
		"Restarting into the new version. This page works again in about a minute; reload it then."));
	$("up-file-pick").addEventListener("click", () => $("up-file").click());
	$("up-file").addEventListener("change", () => {
		if ($("up-file").files.length) {
			upload($("up-file").files[0]);
			$("up-file").value = "";
		}
	});
	$("up-auto").addEventListener("change", () => upAct("settings", {auto: $("up-auto").checked}, null));
	$("up-token-form").addEventListener("submit", (ev) => {
		ev.preventDefault();
		upAct("settings", {token: $("up-token").value}, $("up-token-save")).then(() => $("up-token").value = "");
	});
	call("GET", `${UP}/state`).then(renderUpdate).catch((ex) => showError(ex.message));
	refresh().catch((ex) => showError(ex.message));
	setInterval(tickClock, 1000);
	// The sync state changes slowly. The firmware is drawn again too: Restart and Factory reset wait while an
	// update is on trial and come back once it is confirmed. Its dialogs and fields are not rebuilt.
	setInterval(() => call("GET", "state").then((s) => {
		renderTime(s.time);
		renderFirmware(s.firmware);
	}).catch(() => null), 30000);
});
