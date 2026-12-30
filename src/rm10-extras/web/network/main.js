// Network page. Network names come from the air: they are only ever set as text, never as HTML.

const API = "../api/extras/network";
const $ = (id) => document.getElementById(id);

let state = null;
let scanned = null;
let openSsid = null;
let cableDirty = false;
let nameDirty = false;
let confirming = false;
let shareBusy = false;

function el(tag, props = {}, ...children) {
	const node = document.createElement(tag);
	for (const [key, value] of Object.entries(props)) {
		if (key === "class") {
			node.className = value;
		} else if (key.startsWith("on")) {
			node.addEventListener(key.slice(2), value);
		} else {
			node.setAttribute(key, value);
		}
	}
	for (const child of children) {
		if (child !== null && child !== undefined) {
			node.append(child);
		}
	}
	return node;
}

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

async function act(button, work) {
	button.disabled = true;
	try {
		showError(null);
		await work();
	} catch (ex) {
		showError(ex.message);
	} finally {
		button.disabled = false;
	}
}

function signalIcon(percent) {
	const ns = "http://www.w3.org/2000/svg";
	const svg = document.createElementNS(ns, "svg");
	svg.setAttribute("width", "20");
	svg.setAttribute("height", "16");
	svg.setAttribute("viewBox", "0 0 20 16");
	svg.setAttribute("class", "net-sig");
	svg.setAttribute("role", "img");
	svg.setAttribute("aria-label", `Signal ${percent}%`);
	const bars = [[1, 11, 4, 0], [6, 8, 7, 25], [11, 5, 10, 50], [16, 1, 14, 75]];
	for (const [x, y, h, min] of bars) {
		const rect = document.createElementNS(ns, "rect");
		for (const [k, v] of Object.entries({x: x, y: y, width: 3, height: h, rx: 1})) {
			rect.setAttribute(k, v);
		}
		rect.setAttribute("fill", (min === 0 || percent > min) ? "#c3c3c3" : "#5d6168");
		svg.append(rect);
	}
	return svg;
}

function addresses(list) {
	return list.map((a) => a.address + (a.dhcp ? " by DHCP" : "")).join(", ");
}

const SECURITY = {psk: "WPA2", sae: "WPA3", open: "Open", unsupported: "Not supported"};

// ===== Rendering

function renderState() {
	const s = state;
	$("head-name").textContent = s.hostname;
	const ip = [...s.cable.ip, ...s.wifi.ip].map((a) => a.address).join(", ");
	$("head-ip").textContent = ip ? `· ${ip}` : "";

	const wifi = s.wifi;
	const connected = wifi.state === "COMPLETED";
	$("wifi-dot").className = "net-dot" + (connected ? " on" : (wifi.state === "DISCONNECTED" || wifi.state === "INACTIVE" ? "" : " busy"));
	$("wifi-title").textContent = connected ? "" : (wifi.state === "SCANNING" || wifi.state.includes("ASSOC") ? "Connecting…" : "Not connected");
	if (connected) {
		$("wifi-title").append("Connected to" + " ", el("b", {}, wifi.ssid));
		const parts = [`${wifi.band}, channel ${wifi.channel}`];
		if (wifi.signal !== undefined) {
			parts.push(`signal ${wifi.signal}%`);
		}
		if (wifi.ip.length) {
			parts.push(addresses(wifi.ip));
		}
		$("wifi-detail").textContent = parts.join(" · ");
	} else if (wifi.state === "UNAVAILABLE") {
		$("wifi-title").textContent = "Wi-Fi not available";
		$("wifi-detail").textContent = wifi.error;
	} else {
		$("wifi-detail").textContent = s.saved.length ? "" : "No saved networks: pick one below";
	}

	const job = s.job;
	const jobBox = $("job");
	jobBox.hidden = !job.state;
	jobBox.className = "net-job" + (job.state === "done" ? " ok" : "");
	if (job.state === "running") {
		jobBox.textContent = `Joining “${job.ssid}”…`;
	} else if (job.state === "done") {
		jobBox.textContent = `Joined “${job.ssid}”.`;
	} else if (job.state === "failed") {
		jobBox.textContent = `Could not join “${job.ssid}”: ${job.error}. The device went back to its saved networks.`;
	}

	const cable = s.cable;
	$("cable-dot").className = "net-dot" + (cable.carrier ? " on" : "");
	$("cable-title").textContent = cable.carrier
		? (cable.ip.length ? `Connected · ${addresses(cable.ip)}` : "Connected, waiting for an address")
		: "No cable connected";

	renderCable();
	renderShare();
	renderTimezone();
	renderSaved();
	renderScan();
}

// ===== Time zone

let zones = null;
let tzDirty = false;

function offsetText(minutes) {
	if (!minutes) {
		return "UTC";
	}
	const a = Math.abs(minutes);
	const m = a % 60;
	return `UTC${minutes < 0 ? "\u2212" : "+"}${Math.floor(a / 60)}${m ? ":" + String(m).padStart(2, "0") : ""}`;
}

function renderTimezone() {
	const tz = state.timezone;
	$("tz-zone").textContent = tz.zone;
	$("tz-offset").textContent = `\u00b7 ${offsetText(tz.offset)}`;
	const select = $("tz-select");
	if (zones && select.options.length === 0) {
		for (const z of zones) {
			select.append(el("option", {value: z.zone}, `${z.zone.replace(/_/g, " ")} (${offsetText(z.offset)})`));
		}
	}
	if (!tzDirty && zones) {
		select.value = tz.zone;
	}
	// The browser's own zone, when the device is on another one and has it.
	let browser = "";
	try {
		browser = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
	} catch {
		browser = "";
	}
	const known = zones && zones.some((z) => z.zone === browser);
	$("tz-browser").textContent = browser;
	$("tz-suggest").hidden = !(known && browser !== tz.zone);
}

async function setTimezone(button, zone) {
	await act(button, async () => {
		await call("POST", "timezone", {zone});
		tzDirty = false;
		await refresh();
	});
}

function renderCable() {
	const c = state.cable;
	if (!cableDirty) {
		$("mode-dhcp").checked = (c.mode === "dhcp");
		$("mode-static").checked = (c.mode === "static");
		$("c-address").value = c.address;
		$("c-gateway").value = c.gateway;
		$("c-dns").value = c.dns;
		$("static-fields").hidden = (c.mode !== "static");
	}
	if (!nameDirty) {
		$("hostname").value = state.hostname;
	}
	const note = $("cable-note");
	note.hidden = !c.pending;
	note.className = "net-job";
	note.textContent = "New cable settings applied. Keeping them, since this page can still reach the device…";
	if (c.pending && !confirming) {
		// This page reached the device after the change, so the change did not cut it off: keep it.
		confirming = true;
		call("POST", "cable/confirm", {}).then(refresh).catch((ex) => showError(ex.message)).finally(() => {
			confirming = false;
		});
	}
}

const SHARE = {
	"off": ["Off", "A device plugged into the cable, such as a Raspberry Pi, joins the same network as this device's Wi-Fi"],
	"gave-up": ["Off: no Wi-Fi after the restart", "The adapter was missing, or did not connect within 5 minutes. Turn it on again once the Wi-Fi works"],
	"no-adapter": ["Off: no Wi-Fi adapter", "Your choice is saved. It starts again when the adapter is plugged in"],
	"starting": ["Starting\u2026", ""],
	"no-wifi": ["Off: Wi-Fi is not connected", "Your choice is saved. It starts by itself when the Wi-Fi connects"],
	"no-cable": ["Ready", "Plug a device into the cable"],
	"checking": ["Checking the cable\u2026", "Making sure there is no router on it"],
	"router": ["Not bridging: the cable has a router", "Plug the cable into the device that needs a network instead"],
	"fixed": ["Not bridging: the cable has a fixed address", "Set the cable to Automatic (DHCP) above"],
	"on": ["Bridged", "Waiting for the wired device to ask for an address"],
};

function renderShare() {
	const share = state.share;
	const [title, detail] = SHARE[share.state] || [share.state, ""];
	$("share-dot").className = "net-dot" + (share.state === "on" ? " on" : (share.on && share.state !== "no-adapter" ? " busy" : ""));
	$("share-title").textContent = title;
	$("share-detail").textContent = share.devices.length
		? `On the Wi-Fi's network: ${share.devices.join(", ")}`
		: detail;
	$("share-toggle").textContent = share.on ? "Turn off" : "Turn on";
	if (!shareBusy) {
		$("share-toggle").disabled = false;
	}
}

function renderSaved() {
	const box = $("saved");
	box.replaceChildren();
	if (!state.saved.length) {
		box.append(el("div", {class: "net-empty"}, "None yet"));
		return;
	}
	const ids = state.saved.map((n) => n.id);
	state.saved.forEach((net, pos) => {
		const move = (delta) => (ev) => act(ev.currentTarget, async () => {
			const order = [...ids];
			[order[pos], order[pos + delta]] = [order[pos + delta], order[pos]];
			await call("POST", "wifi/order", {ids: order});
			await refresh();
		});
		const up = el("button", {class: "small", type: "button", "aria-label": `Move ${net.ssid} up`, onclick: move(-1)}, "Up");
		const down = el("button", {class: "small", type: "button", "aria-label": `Move ${net.ssid} down`, onclick: move(1)}, "Down");
		up.disabled = (pos === 0);
		down.disabled = (pos === ids.length - 1);
		const forget = el("button", {class: "small", type: "button"}, "Forget");
		let armed = null;
		forget.addEventListener("click", (ev) => {
			if (armed === null) {
				// Two clicks: forgetting the network in use drops the device off it.
				forget.textContent = net.current ? "Disconnect and forget?" : "Forget?";
				armed = setTimeout(() => {
					forget.textContent = "Forget";
					armed = null;
				}, 4000);
				return;
			}
			clearTimeout(armed);
			act(ev.currentTarget, async () => {
				await call("POST", "wifi/forget", {id: net.id});
				await refresh();
			});
		});
		box.append(el("div", {class: "net-row"},
			el("span", {class: "net-num"}, String(pos + 1)),
			el("div", {class: "net-name"}, el("div", {class: "net-strong"}, net.ssid)),
			net.current ? el("span", {class: "net-tag"}, "In use") : null,
			up, down, forget,
		));
	});
}

function renderScan() {
	const box = $("nets");
	if (scanned === null) {
		if (!box.childElementCount) {
			box.append(el("div", {class: "net-empty"}, "Scanning…"));
		}
		return;
	}
	box.replaceChildren();
	if (!scanned.length) {
		box.append(el("div", {class: "net-empty"}, "No networks found"));
		return;
	}
	for (const net of scanned) {
		const current = (state.wifi.state === "COMPLETED" && state.wifi.ssid === net.ssid);
		const row = el("div", {class: "net-row"},
			signalIcon(net.signal),
			el("div", {class: "net-name"},
				el("div", {class: "net-strong"}, net.ssid),
				el("div", {class: "net-small"}, [SECURITY[net.security], ...net.bands].join(" · ") + (net.saved ? " · saved" : "")),
			),
		);
		const wrap = el("div", {}, row);
		if (current) {
			row.append(el("span", {class: "net-tag"}, "Connected"));
		} else if (net.security !== "unsupported") {
			const button = el("button", {class: "small", type: "button"}, "Connect");
			button.addEventListener("click", () => {
				openSsid = (openSsid === net.ssid ? null : net.ssid);
				renderScan();
			});
			row.append(button);
			if (openSsid === net.ssid) {
				wrap.append(joinForm(net));
			}
		}
		box.append(wrap);
	}
}

function joinForm(net) {
	const needsPass = (net.security !== "open");
	const pass = el("input", {type: "password", id: "join-pass", maxlength: "63", autocomplete: "new-password",
		placeholder: "8 to 63 characters"});
	const join = el("button", {class: "primary", type: "submit"}, "Join");
	const cancel = el("button", {type: "button", onclick: () => {
		openSsid = null;
		renderScan();
	}}, "Cancel");
	const form = el("form", {class: "net-join"},
		needsPass ? el("label", {for: "join-pass"}, "Password") : null,
		needsPass ? pass : null,
		join, cancel,
	);
	form.addEventListener("submit", (ev) => {
		ev.preventDefault();
		act(join, async () => {
			await call("POST", "wifi/connect", {ssid: net.ssid, password: pass.value});
			openSsid = null;
			await refresh();
		});
	});
	setTimeout(() => pass.focus(), 0);
	return form;
}

// ===== Loop

async function refresh() {
	state = await call("GET", "state");
	renderState();
}

async function scan(button) {
	await act(button, async () => {
		button.textContent = "Scanning…";
		try {
			scanned = (await call("POST", "wifi/scan", {})).networks;
		} finally {
			button.textContent = "Scan again";
		}
		renderScan();
	});
}

async function tick() {
	try {
		// A form being typed into is not redrawn under the cursor.
		if (openSsid === null) {
			await refresh();
		}
	} catch (ex) {
		showError(`${ex.message}. Still trying…`);
	}
	setTimeout(tick, (state && state.job.state === "running") ? 1000 : 3000);
}

document.addEventListener("DOMContentLoaded", async () => {
	$("scan").addEventListener("click", (ev) => scan(ev.currentTarget));
	$("hidden-form").addEventListener("submit", (ev) => {
		ev.preventDefault();
		const button = ev.currentTarget.querySelector("button");
		act(button, async () => {
			await call("POST", "wifi/connect", {ssid: $("hidden-ssid").value, password: $("hidden-pass").value, hidden: true});
			$("hidden-pass").value = "";
			await refresh();
		});
	});
	const cableForm = $("cable-form");
	cableForm.addEventListener("input", () => {
		cableDirty = true;
		$("static-fields").hidden = !$("mode-static").checked;
	});
	cableForm.addEventListener("submit", (ev) => {
		ev.preventDefault();
		act($("cable-apply"), async () => {
			await call("POST", "cable", {
				mode: ($("mode-static").checked ? "static" : "dhcp"),
				address: $("c-address").value,
				gateway: $("c-gateway").value,
				dns: $("c-dns").value,
			});
			cableDirty = false;
			await refresh();
		});
	});
	$("cable-revert").addEventListener("click", () => {
		cableDirty = false;
		renderCable();
	});
	$("share-toggle").addEventListener("click", (ev) => {
		shareBusy = true;
		act(ev.currentTarget, async () => {
			await call("POST", "share", {on: !state.share.on});
			await refresh();
		}).finally(() => {
			shareBusy = false;
		});
	});
	$("hostname").addEventListener("input", () => {
		nameDirty = true;
	});
	$("name-form").addEventListener("submit", (ev) => {
		ev.preventDefault();
		act(ev.currentTarget.querySelector("button"), async () => {
			await call("POST", "hostname", {name: $("hostname").value});
			nameDirty = false;
			await refresh();
		});
	});
	$("tz-select").addEventListener("change", () => {
		tzDirty = true;
	});
	$("tz-form").addEventListener("submit", (ev) => {
		ev.preventDefault();
		setTimezone(ev.currentTarget.querySelector("button"), $("tz-select").value);
	});
	$("tz-use").addEventListener("click", (ev) => setTimezone(ev.currentTarget, $("tz-browser").textContent));
	try {
		zones = (await call("GET", "timezones")).zones;
	} catch (ex) {
		showError(ex.message);
	}
	await tick();
	await scan($("scan"));
});
