// First password page: no login here. The device shows a code on its front screen; this page sends it
// back with the new password, once. The API refuses everything when the web already has a password.
// After the reset button was pressed (button.window > 0) a browser can instead ask for a number N, and the
// owner presses the button N times at the device. The token of that claim stays in this variable only:
// not in storage, not in the URL.

const API = "../api/extras/setup";
const $ = (id) => document.getElementById(id);
const MIN = 8;

const POLL_MS = 1500;
const REFUSED = {
	two: "Another browser asked at the same time, so both were refused. Do not press the button. Close other tabs, or connect the device to a network only you use, then ask again.",
	count: "The count did not match. Ask again.",
	expired: "The number expired. Ask again.",
};

let busy = false;
let done = false;
let button = false; // The button flow is showing (a window is open, and the code was not chosen)
let confirmed = false;
let token = "";
let windowEnd = 0; // Date.now() when the button's window ends
let claimEnd = 0; // Date.now() when the number expires
let graceEnd = 0; // Date.now() when the device stops counting an expired number (asking again before it counts as a second browser)
let retryEnd = 0; // Date.now() when the device lets this browser ask for a number again (after a 429)
let view = "start";
let asking = false;
let poll = null;
let tick = null;
let chosenCode = false; // The owner picked the code form: the page does not move them to the button flow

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
	if (resp.status === 409 && path !== "claim") { // There, 409 is "no window", not "has a password"
		showDone();
	}
	if (!resp.ok) {
		const error = new Error(data.error || `The device answered ${resp.status}`);
		error.retryAfter = data.retry_after || 0;
		throw error;
	}
	return data;
}

function showDone() {
	done = true; // Nothing left to count down or to look at
	stopPolling();
	clearInterval(tick);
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
		note(`At least ${MIN} characters.`, true);
	} else if (again && again !== pass) {
		note("The two passwords differ.", true);
	} else if (again && again === pass) {
		note("Passwords match.", false);
	} else {
		note("", false);
	}
	const proven = button ? confirmed : digits().length === 6;
	$("create").disabled = busy || !proven || pass.length < MIN || again !== pass;
}

function clock(seconds) {
	const s = Math.max(0, Math.ceil(seconds));
	return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

// The parts of the button flow: "start", "press", "two", "expired" or "confirmed".
function claimView(next) {
	view = next;
	$("claim-start").hidden = next !== "start";
	$("claim-press").hidden = next !== "press";
	$("claim-two").hidden = next !== "two";
	$("claim-expired").hidden = next !== "expired";
	$("claim-ok").hidden = next !== "confirmed";
	$("fields").hidden = next !== "confirmed";
	updateAgain();
	confirmed = next === "confirmed";
	check();
}

// "Ask again" after an expired number waits until the device has stopped counting that number.
function updateAgain() {
	const wait = view === "expired" ? Math.ceil((graceEnd - Date.now()) / 1000) : 0;
	for (const again of document.querySelectorAll(".again")) {
		again.disabled = asking || wait > 0;
		again.textContent = wait > 0 ? `Ask again in ${clock(wait)}` : "Ask again";
	}
	const hold = view === "start" ? Math.ceil((retryEnd - Date.now()) / 1000) : 0;
	$("ask").disabled = asking || hold > 0;
	$("ask").textContent = hold > 0 ? `Ask for a number in ${clock(hold)}` : "Ask for a number";
}

function stopPolling() {
	clearInterval(poll);
	poll = null;
	token = "";
}

function showCode() {
	// The code form, as it was before the button: the screen shows the code
	button = false;
	stopPolling();
	clearInterval(tick);
	$("claim").hidden = true;
	$("left").hidden = true;
	$("intro-button").hidden = true;
	$("intro-code").hidden = false;
	$("code-row").hidden = false;
	$("code").required = true;
	$("fields").hidden = false;
	confirmed = false;
	check();
}

function showButton() {
	button = true;
	$("claim").hidden = false;
	$("left").hidden = false;
	$("intro-button").hidden = false;
	$("intro-code").hidden = true;
	$("code-row").hidden = true;
	$("code").required = false; // Hidden, so it cannot hold up the submit
	claimView("start");
	clearInterval(tick);
	tick = setInterval(onTick, 500);
	onTick();
}

async function onTick() {
	if (done) {
		return;
	}
	updateAgain();
	const left = (windowEnd - Date.now()) / 1000;
	$("left").textContent = `${clock(left)} left`;
	if (left <= 0) {
		// The window ended: the page goes back to the code form, or to the login if a password exists
		await start();
		return;
	}
	if (token && !confirmed && claimEnd && view === "press") {
		const claimLeft = (claimEnd - Date.now()) / 1000;
		$("wait").textContent = `Waiting for the presses. The number expires in ${clock(claimLeft)}.`;
		if (claimLeft <= -10) {
			// Only the device says when a number is over (it may have confirmed it just now): the look
			// goes on until it does, and this is for a device that does not answer
			stopPolling();
			claimView("expired");
		}
	}
}

async function askNumber() {
	asking = true;
	updateAgain();
	try {
		const claim = await call("POST", "claim", {});
		token = claim.token;
		claimEnd = Date.now() + claim.expires_in * 1000;
		graceEnd = claimEnd + (claim.grace || 0) * 1000;
		showNumber(1, claim.n);
		claimView("press");
		onTick();
		clearInterval(poll);
		poll = setInterval(askState, POLL_MS);
	} catch (ex) {
		note(ex.message, true);
		retryEnd = ex.retryAfter ? Date.now() + ex.retryAfter * 1000 : 0;
		claimView("start");
		await start(); // No window any more: back to the code form
	} finally {
		asking = false;
		updateAgain();
	}
}

function showNumber(step, n) {
	$("step").textContent = `Step ${step} of 2`;
	$("n").textContent = String(n);
	$("press-text").textContent = step === 1
		? `Press the reset button ${n} times, about once a second. This number is for this browser only. Press only when this page asks.`
		: `Now press it ${n} times.`;
}

async function askState() {
	const asked = token;
	if (!asked || done) {
		return;
	}
	let state;
	try {
		state = await call("POST", "claim-state", {token: asked});
	} catch {
		return; // A moment without an answer: the next look will do
	}
	if (token !== asked) {
		return; // An answer about a number this page no longer holds
	}
	if (state.state === "confirmed") {
		clearInterval(poll);
		poll = null; // The token stays, for the password
		claimView("confirmed");
		note("", false);
		$("pass").focus();
	} else if (state.state === "second") {
		showNumber(2, state.n2);
	} else if (state.state === "refused" && state.reason === "expired") {
		stopPolling();
		claimView("expired");
	} else if (state.state === "refused") {
		stopPolling();
		$("two-text").textContent = state.reason === "two" ? REFUSED.two : REFUSED.count;
		claimView("two");
	} else if (state.state === "expired" || state.state === "unknown") {
		stopPolling();
		claimView("expired");
	}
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

async function start() {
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
	const seconds = (state.button && state.button.window) || 0;
	if (seconds > 0) {
		windowEnd = Date.now() + seconds * 1000;
		if (!button) {
			showButton();
		}
	} else if (button || !started) {
		showCode();
		started = true;
		await askCode();
		$("code").focus();
	}
}

let started = false;

// In the code form the page looks at the state now and then: the owner may have opened /setup/ before
// pressing the reset button, and then the button flow is the one to show.
async function watch() {
	if (button || chosenCode || done || busy || !started) {
		return;
	}
	try {
		const state = await call("GET", "state");
		const seconds = (state.button && state.button.window) || 0;
		if (state.needed && seconds > 0 && !button && !chosenCode && !done) {
			windowEnd = Date.now() + seconds * 1000;
			showButton();
		}
	} catch {
		// The next look will do
	}
}

document.addEventListener("DOMContentLoaded", async () => {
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
	$("ask").addEventListener("click", askNumber);
	for (const again of document.querySelectorAll(".again")) {
		again.addEventListener("click", askNumber);
	}
	$("use-code").addEventListener("click", async (ev) => {
		ev.preventDefault();
		started = true;
		chosenCode = true;
		showCode();
		await askCode();
		$("code").focus();
	});
	$("form").addEventListener("submit", async (ev) => {
		ev.preventDefault();
		if ($("create").disabled) {
			return;
		}
		busy = true;
		check();
		try {
			const body = {
				password: $("pass").value,
				zone: ($("tz-row").hidden || !$("tz").checked) ? "" : zone,
			};
			if (button) {
				body.token = token;
			} else {
				body.code = digits();
			}
			await call("POST", "password", body);
			done = true;
			stopPolling();
			clearInterval(tick);
			$("pass").value = $("again").value = "";
			note("Created. Taking you to the login…", false);
			setTimeout(() => {
				location.href = "../login/";
			}, 1500);
		} catch (ex) {
			note(ex.message, true);
			if (button) {
				// The token did not take (the window ended, or the claim is gone): ask the device again
				if (/confirmed|button/.test(ex.message)) {
					stopPolling();
					claimView("expired");
				}
			} else if (/new one/.test(ex.message)) {
				// The code is gone after too many tries or when it expired: the screen gets a new one.
				$("code").value = "";
				await askCode();
			}
		} finally {
			busy = false;
			check();
		}
	});
	await start();
	setInterval(watch, 3000);
});
