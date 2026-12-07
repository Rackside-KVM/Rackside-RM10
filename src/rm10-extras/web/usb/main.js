// USB identity page.

const API = "../api/extras/privacy";
const $ = (id) => document.getElementById(id);
const KEYS = ["manufacturer", "product", "vendor_id", "product_id", "serial",
	"cdrom_vendor", "cdrom_product", "flash_vendor", "flash_product"];
let saved = null;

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

function fill() {
	const form = $("usb-form");
	for (const key of KEYS) {
		form.elements[key].value = saved[key];
	}
	$("reset").disabled = !saved.custom;
}

async function load() {
	saved = (await call("GET", "state")).usb;
	fill();
}

async function apply(body, button) {
	const buttons = document.querySelectorAll("#usb-form button");
	buttons.forEach((b) => b.disabled = true);
	$("note").hidden = false;
	$("note").textContent = "Applying: the USB devices reconnect on the controlled computer…";
	try {
		showError(null);
		await call("POST", "usb", body);
		await load();
		$("note").textContent = "Applied.";
	} catch (ex) {
		$("note").hidden = true;
		showError(ex.message);
	} finally {
		buttons.forEach((b) => b.disabled = false);
		if (saved) {
			$("reset").disabled = !saved.custom;
		}
	}
}

document.addEventListener("DOMContentLoaded", async () => {
	$("usb-form").addEventListener("submit", (ev) => {
		ev.preventDefault();
		const body = {};
		for (const key of KEYS) {
			body[key] = ev.currentTarget.elements[key].value.trim();
		}
		apply(body);
	});
	$("revert").addEventListener("click", () => {
		showError(null);
		fill();
	});
	$("reset").addEventListener("click", () => apply({reset: true}));
	try {
		await load();
	} catch (ex) {
		showError(ex.message);
	}
});
