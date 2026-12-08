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

	const serial = state.serial;
	const sw = $("serial");
	sw.setAttribute("aria-checked", String(serial.on));
	sw.disabled = serial.forced || (!serial.on && !serial.root_password);
	$("serial-title").textContent = serial.on ? "On" : "Off";
	if (serial.forced) {
		$("serial-detail").textContent = "Always on in the development image";
	} else if (!serial.on && !serial.root_password) {
		$("serial-detail").textContent = "Set a root password first: log in over SSH and run passwd";
	} else if (serial.on) {
		$("serial-detail").textContent = "Shows on the controlled computer as /dev/ttyACM0 (Linux) or /dev/cu.usbmodem\u2026 (macOS)";
	} else {
		$("serial-detail").textContent = "No serial port on the USB cable";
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
		$("serial-title").textContent = on ? "Turning on\u2026" : "Turning off\u2026";
		$("serial-detail").textContent = "The USB devices reconnect on the controlled computer";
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
	call("GET", "screen-pin").then(renderPin).catch((ex) => showError(ex.message));
	tick();
});
