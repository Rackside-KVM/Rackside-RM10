// The page on the phone during the setup by phone (phone.py): pick a network, type its password, and follow
// the join. As the canvas board PhoneSetup draws it.
const API = "/api/extras/phone/";
const $ = (id) => document.getElementById(id);
const AMBER = "#d5a442", GREEN = "#5bd68a", RED = "#ff8a7d";

let picked = null;  // {ssid, security, other}

async function call(method, path, body) {
	const init = {method: method, headers: {}};
	if (body !== undefined) {
		init.headers["Content-Type"] = "application/json";
		init.body = JSON.stringify(body);
	}
	const response = await fetch(API + path, init);
	const data = await response.json().catch(() => ({}));
	if (!response.ok) {
		const ex = new Error(data.error || `Error ${response.status}`);
		ex.status = response.status;
		throw ex;
	}
	return data;
}

function el(tag, cls, text) {
	const e = document.createElement(tag);
	if (cls) e.className = cls;
	if (text !== undefined) e.textContent = text;
	return e;
}

const SVG = "http://www.w3.org/2000/svg";
function svg(attrs, children) {
	const e = document.createElementNS(SVG, "svg");
	for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
	for (const [tag, a] of children) {
		const c = document.createElementNS(SVG, tag);
		for (const [k, v] of Object.entries(a)) c.setAttribute(k, v);
		e.appendChild(c);
	}
	return e;
}

function lockIcon() {
	return svg({width: 14, height: 14, viewBox: "0 0 24 24", fill: "none", stroke: "#9a9fa6", "stroke-width": "2.2", "stroke-linecap": "round", "aria-label": "Password", role: "img"},
		[["rect", {x: 5, y: 11, width: 14, height: 10, rx: 2}], ["path", {d: "M8 11V7a4 4 0 0 1 8 0v4"}]]);
}

function barsIcon(signal) {
	const n = signal >= 67 ? 3 : (signal >= 34 ? 2 : 1);
	const fill = (i) => (i < n ? "#c3c3c3" : "#5a5e65");
	return svg({width: 14, height: 14, viewBox: "0 0 14 14", "aria-label": `Signal ${n} of 3`, role: "img"},
		[["rect", {x: 0, y: 9, width: 3, height: 5, rx: 1, fill: fill(0)}],
		 ["rect", {x: 5, y: 5, width: 3, height: 9, rx: 1, fill: fill(1)}],
		 ["rect", {x: 10, y: 0, width: 3, height: 14, rx: 1, fill: fill(2)}]]);
}

function show(step) {
	$("list-step").hidden = (step !== "list");
	$("form").hidden = (step !== "form");
	$("status").hidden = (step !== "status");
}

function head(title, intro) {
	$("title").textContent = title;
	$("intro").textContent = intro;
	$("intro").hidden = !intro;
}

function closed() {
	show("status");
	head("Wi-Fi closed", "");
	status(RED, "This Wi-Fi is off", "Start the setup by phone again on the device's front screen.");
}

function status(color, title, text) {
	$("dot").style.background = color;
	$("status-head").textContent = title;
	$("status-text").textContent = text;
	$("address").hidden = true;
	$("retry").hidden = true;
}

async function scan() {
	const list = $("list");
	$("rescan").disabled = true;
	list.setAttribute("aria-busy", "true");
	list.replaceChildren(el("div", "ph-row ph-quiet", "Looking for networks…"));
	try {
		const nets = (await call("POST", "scan", {})).networks.filter((n) => n.ssid && n.security !== "unsupported");
		nets.sort((a, b) => (b.saved - a.saved) || (b.signal - a.signal));
		list.replaceChildren();
		for (const n of nets) {
			const row = el("button", "ph-row");
			row.type = "button";
			row.appendChild(el("span", "ph-ssid", n.ssid));
			if (n.saved) row.appendChild(el("span", "ph-tag", "SAVED"));
			if (n.security !== "open") row.appendChild(lockIcon());
			row.appendChild(barsIcon(n.signal));
			row.addEventListener("click", () => pick({ssid: n.ssid, security: n.security, other: false}));
			list.appendChild(row);
		}
		const other = el("button", "ph-row ph-quiet");
		other.type = "button";
		other.appendChild(el("span", "ph-ssid", "Other network…"));
		other.addEventListener("click", () => pick({ssid: "", security: "psk", other: true}));
		list.appendChild(other);
	} catch (ex) {
		if (ex.status === 409) return closed();
		list.replaceChildren(el("div", "ph-row ph-quiet", ex.message));
	} finally {
		list.setAttribute("aria-busy", "false");
		$("rescan").disabled = false;
	}
}

function pick(net) {
	picked = net;
	if (!net.other && net.security === "open") {
		join("");
		return;
	}
	show("form");
	head(net.other ? "Other network" : "Pick your Wi-Fi",
		net.other ? "For a network that does not show its name." : "Type the network's password.");
	$("ssid-row").hidden = !net.other;
	$("chosen").hidden = net.other;
	$("chosen").textContent = net.ssid;
	$("ssid").value = net.ssid;
	$("pass").value = "";
	$("show").checked = false;
	$("pass").type = "password";
	check();
	(net.other ? $("ssid") : $("pass")).focus();
}

function check() {
	const pass = $("pass").value;
	const ssidOk = !picked || !picked.other || new TextEncoder().encode($("ssid").value).length >= 1;
	// A network without a name shown may be open: an empty password is allowed there.
	const passOk = (picked && picked.other && pass === "") || (pass.length >= 8 && pass.length <= 63);
	$("join").disabled = !(ssidOk && passOk);
}

async function join(password) {
	const ssid = picked.other ? $("ssid").value : picked.ssid;
	show("status");
	head("Joining…", "");
	status(AMBER, `Joining ${ssid}`, "This takes up to 30 seconds. Keep this page open.");
	try {
		await call("POST", "join", {ssid: ssid, password: password, hidden: picked.other});
	} catch (ex) {
		if (ex.status === 409) return closed();
		return failed(ssid, ex.message);
	}
	follow(ssid);
}

async function follow(ssid) {
	for (;;) {
		await new Promise((r) => setTimeout(r, 1000));
		let job;
		try {
			job = await call("GET", "job");
		} catch (ex) {
			if (ex.status === 409) return closed();
			continue;  // The radio is busy joining: try again
		}
		if (job.state === "done") {
			if (!job.address) continue;  // Joined, the address comes a moment later
			head("Done", "");
			status(GREEN, `On ${ssid}`, "This Wi-Fi closes in 30 seconds. Join your network again with this phone and open:");
			$("address").textContent = `https://${job.address}`;
			$("address").hidden = false;
			return;
		}
		if (job.state === "failed") return failed(ssid, job.error);
	}
}

function failed(ssid, error) {
	head("Could not join", "");
	// The device's own words for the error; only the wrong password has a text of this page.
	if (error === "Wrong password") {
		status(RED, "Wrong password", `${ssid} refused the password. Nothing changed on the device.`);
	} else {
		status(RED, "Could not join", error || `${ssid} did not answer.`);
	}
	$("retry").hidden = false;
}

document.addEventListener("DOMContentLoaded", () => {
	$("rescan").addEventListener("click", scan);
	$("ssid").addEventListener("input", check);
	$("pass").addEventListener("input", check);
	$("show").addEventListener("change", () => { $("pass").type = $("show").checked ? "text" : "password"; });
	$("back").addEventListener("click", () => { show("list"); head("Pick your Wi-Fi", "The device joins the network you pick here. Its front screen shows how it went too."); });
	$("retry").addEventListener("click", () => pick(picked));
	$("form").addEventListener("submit", (ev) => { ev.preventDefault(); if (!$("join").disabled) join($("pass").value); });
	call("GET", "info").then((info) => { $("name").textContent = info.ssid; scan(); }).catch((ex) => (ex.status === 409 ? closed() : scan()));
});
