// Identity page: the USB device and the screen (EDID) the controlled computer sees.

import {init, t} from "../share/js/i18n.js";
import TEXT from "./text.js";
init(TEXT);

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

const USB_KEYS = [
	"manufacturer", "product", "vendor_id", "product_id", "serial",
	"cdrom_vendor", "cdrom_product", "flash_vendor", "flash_product",
	"mouse_mode", "msd_enabled", "non_hid_disabled", "jiggler_mode",
	"usb_version", "device_version", "max_power", "max_speed", "config_str",
	"kbd_protocol", "kbd_subclass", "kbd_report_length", "kbd_report_desc",
	"mouse_protocol", "mouse_subclass", "mouse_report_length", "mouse_report_desc",
];
const BOOL_KEYS = new Set(["msd_enabled", "non_hid_disabled"]);
const HID_KEYS = [
	"usb_version", "device_version", "max_power", "max_speed", "config_str",
	"kbd_protocol", "kbd_subclass", "kbd_report_length", "kbd_report_desc",
	"mouse_protocol", "mouse_subclass", "mouse_report_length", "mouse_report_desc",
];

function readField(el, key) {
	if (BOOL_KEYS.has(key)) {
		return el.checked ? "true" : "false";
	}
	return el.value.trim();
}

function writeField(el, key, value) {
	if (BOOL_KEYS.has(key)) {
		el.checked = (value === "true");
	} else {
		el.value = value ?? "";
	}
}

function wireBinaryLoader(fileInput, textarea) {
	fileInput.addEventListener("change", async () => {
		const file = fileInput.files && fileInput.files[0];
		if (!file) {
			return;
		}
		if (file.size === 0 || file.size > 4096) {
			showError(t("desc-size"));
			fileInput.value = "";
			return;
		}
		showError(null);
		const buf = new Uint8Array(await file.arrayBuffer());
		textarea.value = Array.from(buf, (b) => b.toString(16).toUpperCase().padStart(2, "0")).join(" ");
		fileInput.value = "";
	});
}

// One form per part of the state: usb or edid.
function section(part, keys, form, note, resetButton, busyText, onFill) {
	let saved = null;
	const fill = () => {
		for (const key of keys) {
			writeField(form.elements[key], key, saved[key]);
		}
		resetButton.disabled = !saved.custom;
		if (onFill) {
			onFill(saved);
		}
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
			note.textContent = t("applied");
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
			body[key] = readField(form.elements[key], key);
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
	const usbForm = $("usb-form");
	const presetSelect = $("usb-preset");
	const drivesSection = $("drives-section");
	const hidAdvanced = $("hid-advanced");
	let presets = {};

	const syncDrivesVisibility = () => {
		drivesSection.hidden = !usbForm.elements["msd_enabled"].checked;
	};
	const detectPreset = (values) => {
		for (const [name, preset] of Object.entries(presets)) {
			if (USB_KEYS.every((k) => (values[k] ?? "") === (preset[k] ?? ""))) {
				return name;
			}
		}
		return "custom";
	};

	usbForm.elements["msd_enabled"].addEventListener("change", syncDrivesVisibility);
	presetSelect.addEventListener("change", () => {
		const chosen = presets[presetSelect.value];
		if (!chosen) {
			return;
		}
		for (const key of USB_KEYS) {
			writeField(usbForm.elements[key], key, chosen[key]);
		}
		syncDrivesVisibility();
	});
	wireBinaryLoader($("kbd-desc-file"), usbForm.elements["kbd_report_desc"]);
	wireBinaryLoader($("mouse-desc-file"), usbForm.elements["mouse_report_desc"]);

	const usb = section("usb", USB_KEYS, usbForm, $("note"), $("reset"), t("applying-usb"), (saved) => {
		presets = saved.presets || {};
		presetSelect.value = detectPreset(saved);
		syncDrivesVisibility();
		if (HID_KEYS.some((k) => Boolean(saved[k]))) {
			hidAdvanced.open = true;
		}
	});
	const edid = section("edid", ["name", "vendor", "product", "serial"],
		$("edid-form"), $("edid-note"), $("edid-reset"), t("applying-edid"));
	try {
		const state = await call("GET", "state");
		usb(state);
		edid(state);
	} catch (ex) {
		showError(ex.message);
	}
});
