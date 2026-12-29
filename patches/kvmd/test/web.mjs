// Exercise the patched PiKVM modules with a manual clock. No browser, network or HID.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const web = resolve(process.argv[2], "web");
const html = readFileSync(resolve(web, "kvm/index.html"), "utf8");
const modules = pathToFileURL(resolve(web, "share/js/kvm") + "/");
let now = 0;
let tick = null;
let draw = null;
let nextTimer = 0;
const timers = new Map();
const saved = new Map();
const elements = new Map();
const noop = () => {};

function el(id) {
	if (!elements.has(id)) {
		assert.ok(html.includes('id="' + id + '"'), id);
		const classes = new Set();
		elements.set(id, Object.assign(new EventTarget(), {
			classList: {
				add: c => classes.add(c),
				remove: c => classes.delete(c),
				contains: c => classes.has(c),
				toggle: (c, on) => on ? classes.add(c) : classes.delete(c),
			},
			matches: () => true,
			getBoundingClientRect: () => ({left: 0, top: 0}),
		}));
		Object.defineProperty(elements.get(id), "valueAsNumber", {
			get() { return Number(this.value); },
		});
	}
	return elements.get(id);
}

const doc = Object.assign(new EventTarget(), {getElementById: el, hidden: false});
Object.defineProperty(globalThis, "navigator", {value: {platform: "Linux", userAgent: "test"}});
Object.assign(globalThis, {
	document: doc,
	window: globalThis,
	location: {protocol: "https:", search: ""},
	getComputedStyle: () => ({getPropertyValue: () => ""}),
	localStorage: {
		getItem: key => saved.get(key) ?? null,
		setItem: (key, value) => saved.set(key, String(value)),
	},
	performance: {now: () => now, timeOrigin: 100000},
	setTimeout: (fn, ms) => {
		const id = nextTimer++;
		timers.set(id, {fn, due: now + ms});
		return id;
	},
	clearTimeout: id => timers.delete(id),
	setInterval: fn => { assert.equal(tick, null); return (tick = fn); },
	clearInterval: () => { tick = null; },
	requestAnimationFrame: fn => { assert.equal(draw, null); return (draw = fn); },
	cancelAnimationFrame: fn => { assert.equal(fn, draw); draw = null; },
});

function advance(ms) {
	now += ms;
	for (const [id, {fn, due}] of timers) {
		if (now >= due) {
			timers.delete(id);
			fn();
		}
	}
}

function fire(target, name, args = {}) {
	target.dispatchEvent(Object.assign(new Event(name), args));
}

const {Mouse} = await import(new URL("mouse.js", modules));
const {MediaStreamer} = await import(new URL("stream_media.js", modules));
const {tools} = await import(new URL("../tools.js", modules));
tools.info = noop;

function mouseTest() {
	// Use the real slider binding, remapping and button handler.
	const left = Object.assign(el("mouse-buttons"), {
		hasAttribute: () => false, getAttribute: () => "left",
	});
	left.getElementsByClassName = () => [left];
	const box = el("stream-box");
	const slider = el("hid-mouse-rate-slider");
	const events = [];
	const mouse = new Mouse(() => ({x: 0, y: 0, width: 65536, height: 65536}), noop);
	const socket = {sendHidEvent: e => events.push(e)};
	mouse.setSocket(socket);
	const move = (x, type = "mousemove", pointerType = "mouse") =>
		fire(box, type, {clientX: x + 32768, clientY: 32768, pointerType});
	const lastX = () => events.at(-1).event.to.x;
	assert.equal(slider.valueAsNumber, 10);
	assert.equal(tick, null);
	move(1);
	assert.equal(lastX(), 1);
	advance(1);
	move(2);
	move(3);
	assert.equal(timers.size, 1);
	assert.equal(lastX(), 1);
	advance(9);
	assert.equal(lastX(), 3);
	assert.equal(timers.size, 0);

	// An interval change reschedules the trailing update, including a late timer.
	advance(2);
	move(4);
	slider.value = 1;
	fire(slider, "input");
	assert.equal(saved.get("hid.mouse.rate"), "1");
	assert.equal(lastX(), 4);
	advance(1);
	move(5, "pointerrawupdate", "pen");
	assert.equal(lastX(), 4);
	move(6, "pointerrawupdate");
	assert.equal(lastX(), 6);
	move(6);
	assert.equal(timers.size, 0);
	move(7);
	now += 3; // A new move beats the overdue callback.
	move(8);
	assert.equal(lastX(), 8);
	assert.equal(timers.size, 0);

	advance(2);
	move(10, "pointerrawupdate");
	move(11); // A different position must not be lost to raw event deduplication.
	advance(1);
	assert.equal(lastX(), 11);
	move(9);
	fire(box, "mousedown", {button: 0});
	assert.equal(events.at(-2).event.to.x, 9);
	assert.equal(events.at(-1).event.state, true);
	fire(box, "mouseup", {button: 0});
	move(10);
	fire(box, "wheel", {deltaX: 0, deltaY: 100});
	assert.equal(events.at(-2).event.to.x, 10);
	assert.equal(events.at(-1).event_type, "mouse_wheel");

	for (const cancel of [
		() => { mouse.setSocket(null); mouse.setSocket(socket); },
		() => mouse.releaseAll(),
		() => { mouse.setState(false, true, true, false); mouse.setState(true, true, true, false); },
		() => fire(el("hid-mute-switch"), "change"),
		() => mouse.setState(true, false, true, false),
	]) {
		advance(10);
		move(11);
		move(12);
		assert.equal(timers.size, 1);
		cancel();
		advance(100);
		assert.equal(lastX(), 11);
		assert.equal(timers.size, 0);
	}

	doc.pointerLockElement = box;
	const count = events.length;
	fire(box, "pointerrawupdate", {pointerType: "mouse", movementX: 9, movementY: 0});
	fire(box, "mousemove", {movementX: 1, movementY: 0});
	fire(box, "mousemove", {movementX: 2, movementY: 0});
	fire(box, "mousemove", {movementX: 3, movementY: 0});
	advance(1);
	assert.equal(events.length, count + 2);
	assert.equal(events.at(-1).event_type, "mouse_relative");
	assert.deepEqual(events.at(-1).event.delta.map(d => d.x), [2, 3]);
	assert.equal(timers.size, 0);
	fire(box, "mousemove", {movementX: 5, movementY: 1});
	doc.pointerLockElement = null;
	fire(doc, "pointerlockchange");
	assert.equal(timers.size, 0);

	mouse.setState(true, true, true, false);
	const touch = x => ({touches: [{target: box, clientX: 32768 + x, clientY: 32768}]});
	fire(box, "touchstart", touch(51));
	fire(box, "touchmove", touch(52));
	fire(box, "touchend");
	assert.equal(lastX(), 52);
	assert.equal(timers.size, 0);
	console.log("Mouse timing, raw fallback, input order, cancellation, pointer lock and touch OK");
}

async function mediaTest() {
	let ws;
	let decoder;
	let closed = 0;
	const painted = [];
	const sent = [];
	el("stream-canvas").getContext = () => ({drawImage: f => painted.push(f.timestamp)});
	globalThis.WebSocket = class {
		constructor() { ws = this; }
		send(data) { if (typeof data !== "string") sent.push(data[0]); }
		close() {}
	};
	globalThis.EncodedVideoChunk = class {
		constructor(data) { Object.assign(this, data); }
	};
	globalThis.VideoDecoder = class {
		constructor(init) { decoder = this; this.state = "unconfigured"; Object.assign(this, init); }
		configure() { this.state = "configured"; }
		decode({timestamp}) {
			this.output({timestamp, displayWidth: 1920, displayHeight: 1080, close: () => closed++});
		}
		close() { assert.notEqual(this.state, "closed"); this.state = "closed"; }
	};
	const player = new MediaStreamer(noop, noop, noop, noop, noop);
	const open = async () => {
		player.ensureStream({source: {online: true}});
		ws.onopen();
		await ws.onmessage({data: JSON.stringify({event_type: "media", event: {video: {
			h264: {profile_level_id: "42e01f"},
		}}})});
	};
	const frame = key => ws.onmessage({data: new Uint8Array([1, key, 42]).buffer});
	const paint = () => { const cb = draw; draw = null; cb(); };
	const row = el("stream-media-stats");
	const rate = () => el("stream-media-rate").innerText;
	const delay = () => el("stream-media-delay").innerText;
	now = 0;
	await open();
	await frame(1);
	advance(4);
	await frame(0);
	advance(6);
	paint();
	advance(10);
	await frame(0);
	advance(10);
	paint();
	advance(970);
	tick();
	assert.deepEqual(painted, [4000, 20000]);
	assert.equal(closed, 3);
	assert.equal(rate(), "3 in/s · 2 drawn/s · 1 replaced/s");
	assert.equal(delay(), "To canvas: 8.0 ms median · 10.0 ms p95");
	await frame(0);
	doc.hidden = true;
	fire(doc, "visibilitychange");
	advance(5000);
	doc.hidden = false;
	fire(doc, "visibilitychange");
	paint();
	advance(1000);
	tick();
	assert.equal(delay(), "To canvas: —");

	await frame(0);
	player.stopStream();
	assert.equal(draw, null);
	assert.equal(closed, 5);
	assert.equal(tick, null);
	assert.ok(row.classList.contains("hidden"));
	await open();
	await frame(0);
	assert.equal(sent.at(-1), 1); // Request an independent frame, not a ping.
	await frame(1);
	advance(4);
	paint();
	advance(1996);
	tick();
	assert.equal(delay(), "To canvas: 4.0 ms median · 4.0 ms p95");
	assert.equal(rate(), "1 in/s · 1 drawn/s · 0 replaced/s");
	// The decoder closes itself on error. A late callback must not draw
	// in a new session, clear its stats or request another shared keyframe.
	await frame(0);
	const previous = decoder;
	previous.state = "closed";
	previous.error(new Error("fixture"));
	assert.equal(draw, null);
	const requests = sent.length;
	await frame(0);
	await frame(0);
	assert.deepEqual(sent.slice(requests), [1]);
	await frame(1);
	paint();
	const last = painted.at(-1);
	previous.decode({timestamp: -1});
	previous.error(new Error("late error"));
	assert.equal(draw, null);
	assert.equal(painted.at(-1), last);
	assert.equal(decoder.state, "configured");
	player.stopStream();
	console.log("Direct H.264 replacement, timing, hidden tab, restart and decoder recovery OK");
}

mouseTest();
await mediaTest();
