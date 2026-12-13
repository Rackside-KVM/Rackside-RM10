// Privacy and ports page.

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

function render(state) {
	const hdmi = state.hdmi;
	for (const input of document.querySelectorAll("input[name=privacy]")) {
		input.checked = (Number(input.value) === hdmi.mode);
		input.closest("label").classList.toggle("on", input.checked);
	}
	let now = hdmi.open ? "Now: the local monitor shows the screen." : "Now: the local monitor is dark.";
	if (hdmi.mode === 3) {
		now += hdmi.watched ? " Someone is watching." : " Nobody is watching.";
	}
	$("hdmi-now").textContent = now;

	renderSsh(state.ssh);
	// The serial console and virtual media are changed on the front screen (Access) or over SSH: read only here.
	const serial = state.serial;
	$("serial-title").textContent = serial.on ? "On" : "Off";
	if (serial.forced) {
		$("serial-detail").textContent = "Always on in the development image";
	} else if (serial.on) {
		$("serial-detail").textContent = "Shows on the controlled computer as /dev/ttyACM0 (Linux) or /dev/cu.usbmodem… (macOS)";
	} else if (serial.weak_password) {
		$("serial-detail").textContent = "Root's password was set with a weak method: log in over SSH and run passwd again";
	} else if (!serial.root_password) {
		$("serial-detail").textContent = "No serial port on the USB cable. Needs a root password, set over SSH";
	} else {
		$("serial-detail").textContent = "No serial port on the USB cable";
	}
	// What the USB gadget really has wins over the saved switch when they disagree (as on the front screen).
	const media = (typeof state.media.gadget === "boolean") ? state.media.gadget : state.media.on;
	$("media-title").textContent = media ? "On" : "Off";
	$("media-detail").textContent = media ? "Drives from the web page" : "No drive on the USB cable";
}

// SSH: the switch, and the keys list redrawn only when it changed (the page reads the state every 3 s).
let shownKeys = "";
function renderSsh(ssh) {
	const sw = $("ssh");
	sw.setAttribute("aria-checked", String(ssh.on));
	sw.disabled = ssh.forced || (!ssh.on && !ssh.has_keys);
	$("ssh-title").textContent = ssh.on ? "On" : "Off";
	$("ssh-detail").textContent = ssh.forced ? "Always on in the development image"
		: (!ssh.has_keys ? "Add a key below to turn it on" : (ssh.on ? "Port 22, with the keys below" : "Nothing listens on port 22"));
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
		empty.textContent = "No keys yet.";
		list.append(empty);
	}
	for (const key of ssh.keys) {
		const row = document.createElement("div");
		row.className = "net-row pv-key";
		const name = document.createElement("div");
		name.className = "net-name";
		const strong = document.createElement("div");
		strong.className = "net-strong";
		strong.textContent = key.comment || "Key without a name";
		const small = document.createElement("div");
		small.className = "net-small";
		small.textContent = `${key.type} · ${key.fp}`;
		name.append(strong, small);
		const remove = document.createElement("button");
		remove.type = "button";
		remove.textContent = "Remove";
		remove.setAttribute("aria-label", `Remove the key ${key.comment || key.fp}`);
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
	$("pin-title").textContent = pin.on ? "PIN set" : "No PIN";
	$("pin-detail").textContent = pin.on
		? "The screen asks for it when it wakes. Removing it unlocks the screen."
		: "Anyone at the rack can use the screen.";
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
	svg.setAttribute("aria-label", "QR code to scan with the authenticator app");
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
	$("tf-title").textContent = !known ? "\u2026" : (on ? "On" : "Off");
	$("tf-detail").textContent = !known ? "" : (on ? "The login asks for the password and a code from the app." : (tfMode === "setup" ? "Setting up: scan the code below." : "The login asks only for the password."));
	$("tf-start").hidden = (tfMode !== "off");
	$("tf-ask-off").hidden = (tfMode !== "on");
	$("tf-confirm-off").hidden = (tfMode !== "confirm-off");
	$("tf-setup").hidden = (tfMode !== "setup");
	$("tf-clock").textContent = !known ? "" : tfClockSynced ? "Codes depend on the clock: this device’s clock is set by a time server. The device has no battery-backed clock, so after a restart the login accepts codes only once a time server answers. On a network without internet access, set a local time server on the System page before turning this on." : "This device’s clock is not set yet, so codes may not match. The device has no battery-backed clock: after every restart the login accepts codes only once a time server answers. Set the time servers on the System page.";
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
		showError(`${ex.message}. Still trying…`);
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
	$("ssh").addEventListener("click", async (ev) => {
		const sw = ev.currentTarget;
		const on = (sw.getAttribute("aria-checked") !== "true");
		busy = true;
		sw.disabled = true;
		$("ssh-title").textContent = on ? "Turning on…" : "Turning off…";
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
					throw new Error("This setup ended: it expired after 10 minutes or was started again in another tab. Turn it on again.");
				}
				throw ex;
			}
			if (answer.wrong) {
				// Emptied first and filled a frame later, so a second wrong code is announced again
				const wrong = $("tf-wrong");
				const text = "That code does not match. Type the newest code; if it still fails, check that the phone's clock is right.";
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
		$("tf-off-code").focus();
	});
	$("tf-keep").addEventListener("click", () => {
		showTwofaError(null);
		$("tf-off-code").value = "";
		tfMode = "on";
		showTwofa();
	});
	$("tf-confirm-off").addEventListener("submit", (ev) => {
		ev.preventDefault();
		const code = $("tf-off-code").value.replace(/\s+/g, "");
		if (!code) {
			$("tf-off-code").focus();
			return;
		}
		twofaAction($("tf-off"), async () => {
			const answer = await call("POST", "twofa/off", {code: code});
			if (answer.wrong) {
				showTwofaError("That code does not match. Type the newest code the app shows; if it still fails, check that the phone's clock is right.");
				$("tf-off-code").select();
				return;
			}
			$("tf-off-code").value = "";
			tfMode = "off";
			await readTwofa();
		});
	});
	showTwofa();
	readTwofa().catch((ex) => showTwofaError(ex.message));
	call("GET", "screen-pin").then(renderPin).catch((ex) => showError(ex.message));
	tick();
});
