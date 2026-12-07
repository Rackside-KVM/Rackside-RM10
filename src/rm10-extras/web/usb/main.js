// Identity page: the USB device and the screen (EDID) the controlled computer sees.

const API = "../api/extras/privacy";
const $ = (id) => document.getElementById(id);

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

// One form per part of the state: usb or edid.
function section(part, keys, form, note, resetButton, busyText) {
	let saved = null;
	const fill = () => {
		for (const key of keys) {
			form.elements[key].value = saved[key];
		}
		resetButton.disabled = !saved.custom;
	};
	const apply = async (body) => {
		const buttons = form.querySelectorAll("button");
		buttons.forEach((b) => b.disabled = true);
		note.hidden = false;
		note.textContent = busyText;
		try {
			showError(null);
			await call("POST", part, body);
			saved = (await call("GET", "state"))[part];
			fill();
			note.textContent = "Applied.";
		} catch (ex) {
			note.hidden = true;
			showError(ex.message);
		} finally {
			buttons.forEach((b) => b.disabled = false);
			if (saved) {
				resetButton.disabled = !saved.custom;
			}
		}
	};
	form.addEventListener("submit", (ev) => {
		ev.preventDefault();
		const body = {};
		for (const key of keys) {
			body[key] = form.elements[key].value.trim();
		}
		if (body.vendor !== undefined) {
			body.vendor = body.vendor.toUpperCase();
		}
		apply(body);
	});
	form.querySelector("button[id$=revert]").addEventListener("click", () => {
		showError(null);
		fill();
	});
	resetButton.addEventListener("click", () => apply({reset: true}));
	return (state) => {
		saved = state[part];
		fill();
	};
}

document.addEventListener("DOMContentLoaded", async () => {
	const usb = section("usb", ["manufacturer", "product", "vendor_id", "product_id", "serial",
		"cdrom_vendor", "cdrom_product", "flash_vendor", "flash_product"],
		$("usb-form"), $("note"), $("reset"), "Applying: the USB devices reconnect on the controlled computer\u2026");
	const edid = section("edid", ["name", "vendor", "product", "serial"],
		$("edid-form"), $("edid-note"), $("edid-reset"), "Applying: the controlled computer rereads its screen\u2026");
	try {
		const state = await call("GET", "state");
		usb(state);
		edid(state);
	} catch (ex) {
		showError(ex.message);
	}
});
