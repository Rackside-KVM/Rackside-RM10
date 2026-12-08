// First password page: no login here. The device shows a code on its front screen; this page sends it
// back with the new password, once. The API refuses everything when the web already has a password.

import {init, t} from "../share/js/i18n.js";
import TEXT from "./text.js";
init(TEXT);

const API = "../api/extras/setup";
const $ = (id) => document.getElementById(id);
const MIN = 8;

let busy = false;
let done = false;

async function call(method, path, body) {
	const opts = {method: method, headers: {}};
	if (body !== undefined) {
		opts.headers["Content-Type"] = "application/json";
		opts.body = JSON.stringify(body);
	}
	const resp = await fetch(`${API}/${path}`, opts);
	let data = {};
	try {
		data = await resp.json();
	} catch {
		// nginx error pages are not JSON
	}
	if (resp.status === 409) {
		showDone();
	}
	if (!resp.ok) {
		throw new Error(data.error || t("answered", resp.status));
	}
	return data;
}

function showDone() {
	$("form").hidden = true;
	$("done").hidden = false;
}

function note(text, bad) {
	$("note").textContent = text;
	$("note").className = bad ? "setup-note bad" : "setup-note";
}

function digits() {
	return $("code").value.replace(/\D/g, "");
}

function check() {
	if (done) {
		return;
	}
	const pass = $("pass").value;
	const again = $("again").value;
	if (pass && pass.length < MIN) {
		note(t("min", MIN), true);
	} else if (again && again !== pass) {
		note(t("differ"), true);
	} else if (again && again === pass) {
		note(t("match"), false);
	} else {
		note("", false);
	}
	$("create").disabled = busy || digits().length !== 6 || pass.length < MIN || again !== pass;
}

async function askCode() {
	try {
		await call("POST", "code", {});
	} catch (ex) {
		note(ex.message, true);
	}
}

function browserZone() {
	try {
		return Intl.DateTimeFormat().resolvedOptions().timeZone || "";
	} catch {
		return "";
	}
}

document.addEventListener("DOMContentLoaded", async () => {
	let state;
	try {
		state = await call("GET", "state");
	} catch (ex) {
		$("form").hidden = false;
		note(ex.message, true);
		return;
	}
	if (!state.needed) {
		showDone();
		return;
	}
	$("form").hidden = false;
	const zone = browserZone();
	if (zone.includes("/") || zone === "UTC") {
		$("tz-name").textContent = zone;
		$("tz-row").hidden = false;
	}
	$("code").addEventListener("input", () => {
		const d = digits().slice(0, 6);
		$("code").value = (d.length > 3 ? `${d.slice(0, 3)} ${d.slice(3)}` : d);
		check();
	});
	$("pass").addEventListener("input", check);
	$("again").addEventListener("input", check);
	$("form").addEventListener("submit", async (ev) => {
		ev.preventDefault();
		if ($("create").disabled) {
			return;
		}
		busy = true;
		check();
		try {
			await call("POST", "password", {
				code: digits(),
				password: $("pass").value,
				zone: ($("tz-row").hidden || !$("tz").checked) ? "" : zone,
			});
			done = true;
			$("pass").value = $("again").value = "";
			note(t("created"), false);
			setTimeout(() => {
				location.href = "../login/";
			}, 1500);
		} catch (ex) {
			note(ex.message, true);
			// The code is gone after too many tries or when it expired: the screen gets a new one.
			if (/new one/.test(ex.message)) {
				$("code").value = "";
				await askCode();
			}
		} finally {
			busy = false;
			check();
		}
	});
	await askCode();
	$("code").focus();
});
