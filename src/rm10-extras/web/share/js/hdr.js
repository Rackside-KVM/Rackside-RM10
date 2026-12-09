// HDR input on the KVM page (kvmd patch 0007 loads this): the "HDR input" switch in the System menu,
// under Video mode, and the picture drawn again over the stream by the browser's GPU.
//
// When the computer sends HDR, the capture gets its PQ-coded BT.2020 picture as plain video, so it looks
// pale. The capture chip does not say when that happens, so the person says it with the switch. Then:
// - a browser and display that show HDR (dynamic-range: high and a WebGPU canvas with extended tone
//   mapping) get the picture in HDR, with nothing to choose;
// - otherwise it is converted to SDR (WebGL 2) right away, and the menu says so; "Don't convert" turns
//   that off for this browser (and "Convert to SDR" back on).
// Nothing changes on the device or in the stream; this works the same in the three video modes.

// English only, like the rest of PiKVM's KVM page.
const WORDS = {
	"hdr-label": "HDR input:",
	"hdr-tip": "The computer is sending HDR",
	"hdr-tip-no": "This browser can't convert the picture (needs WebGL 2)",
	"hdr-shown": "Shown in HDR: this display supports it.",
	"hdr-offer-title": "Not converted",
	"hdr-offer-text": "This display can't show HDR, so the picture looks washed out.",
	"hdr-convert": "Convert to SDR",
	"hdr-converted": "This display can't show HDR: converted to SDR.",
	"hdr-undo": "Don't convert",
};
const t = (key) => WORDS[key];

const KEY_ON = "stream.hdr";
const KEY_SDR = "stream.hdr.sdr";
// The code value of SDR white in the HDR picture: PQ of 203 nits (ITU-R BT.2408 reference white).
const WHITE = 0.5807;
const $ = (id) => document.getElementById(id);

function stored(key, def = false) {
	const v = window.localStorage.getItem(key);
	return v === null ? def : v === "1";
}

function store(key, value) {
	window.localStorage.setItem(key, value ? "1" : "0");
}

// ---------------------------------------------------------------------------------------------------
// Shaders. The same steps in GLSL (WebGL 2, SDR) and WGSL (WebGPU, HDR): PQ to linear light relative
// to SDR white, BT.2020 primaries to the output's (BT.709 for SDR, Display P3 for HDR), sRGB coding.

const GLSL_VS = `#version 300 es
out vec2 uv;
void main() {
	vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
	uv = vec2(p.x, 1.0 - p.y);
	gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

const GLSL_FS = `#version 300 es
precision highp float;
in vec2 uv;
uniform sampler2D tex;
uniform float white;
out vec4 color;
vec3 pq(vec3 e) {
	vec3 p = pow(clamp(e, 0.0, 1.0), vec3(1.0 / 78.84375));
	return pow(max(p - 0.8359375, 0.0) / (18.8515625 - 18.6875 * p), vec3(1.0 / 0.1593017578125));
}
vec3 srgb(vec3 x) {
	return mix(12.92 * x, 1.055 * pow(x, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, x));
}
void main() {
	vec3 lin = pq(texture(tex, uv).rgb) / pq(vec3(white)).r;
	vec3 c = vec3(dot(vec3(1.6605, -0.5876, -0.0728), lin),
	              dot(vec3(-0.1246, 1.1329, -0.0083), lin),
	              dot(vec3(-0.0182, -0.1006, 1.1187), lin));
	color = vec4(srgb(clamp(c, 0.0, 1.0)), 1.0);
}`;

const WGSL = `
struct V { @builtin(position) pos: vec4f, @location(0) uv: vec2f };
@vertex fn vs(@builtin(vertex_index) i: u32) -> V {
	let p = vec2f(f32((i << 1u) & 2u), f32(i & 2u));
	var o: V;
	o.pos = vec4f(p * 2.0 - 1.0, 0.0, 1.0);
	o.uv = vec2f(p.x, 1.0 - p.y);
	return o;
}
@group(0) @binding(0) var smp: sampler;
@group(0) @binding(1) var tex: texture_2d<f32>;
@group(0) @binding(2) var<uniform> white: vec4f;
fn pq(e: vec3f) -> vec3f {
	let p = pow(clamp(e, vec3f(0.0), vec3f(1.0)), vec3f(1.0 / 78.84375));
	return pow(max(p - 0.8359375, vec3f(0.0)) / (18.8515625 - 18.6875 * p), vec3f(1.0 / 0.1593017578125));
}
fn srgb(x: vec3f) -> vec3f {
	return select(1.055 * pow(x, vec3f(1.0 / 2.4)) - 0.055, 12.92 * x, x <= vec3f(0.0031308));
}
@fragment fn fs(v: V) -> @location(0) vec4f {
	let lin = pq(textureSample(tex, smp, v.uv).rgb) / pq(white.xyz).x;
	let c = vec3f(dot(vec3f(1.3436, -0.2822, -0.0614), lin),
	              dot(vec3f(-0.0653, 1.0758, -0.0105), lin),
	              dot(vec3f(0.0028, -0.0196, 1.0168), lin));
	return vec4f(srgb(max(c, vec3f(0.0))), 1.0);
}`;

function glRenderer(canvas) {
	const gl = canvas.getContext("webgl2", {alpha: false, antialias: false, depth: false});
	if (!gl) {
		return null;
	}
	const shader = (type, src) => {
		const s = gl.createShader(type);
		gl.shaderSource(s, src);
		gl.compileShader(s);
		if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
			throw new Error(gl.getShaderInfoLog(s));
		}
		return s;
	};
	const prog = gl.createProgram();
	gl.attachShader(prog, shader(gl.VERTEX_SHADER, GLSL_VS));
	gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, GLSL_FS));
	gl.linkProgram(prog);
	if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
		throw new Error(gl.getProgramInfoLog(prog));
	}
	gl.useProgram(prog);
	gl.uniform1f(gl.getUniformLocation(prog, "white"), WHITE);
	const tex = gl.createTexture();
	gl.bindTexture(gl.TEXTURE_2D, tex);
	gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
	gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
	gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
	gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
	// The coded values as they come: no colour conversion of the frame on upload.
	gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
	gl.bindVertexArray(gl.createVertexArray());
	return {
		draw(src, w, h) {
			if (canvas.width !== w || canvas.height !== h) {
				canvas.width = w;
				canvas.height = h;
			}
			gl.viewport(0, 0, w, h);
			gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src);
			gl.drawArrays(gl.TRIANGLES, 0, 3);
		},
		lost: () => gl.isContextLost(),
	};
}

// Why the last gpuRenderer() gave no HDR canvas, for the console.
let noHdr = "";

// An HDR canvas, or null when the display, the browser or WebGPU cannot show one.
async function gpuRenderer(canvas) {
	if (!window.matchMedia("(dynamic-range: high)").matches) {
		noHdr = "the display is not HDR (dynamic-range: high)";
		return null;
	}
	if (!navigator.gpu) {
		noHdr = "no WebGPU in this browser";
		return null;
	}
	const adapter = await navigator.gpu.requestAdapter();
	if (!adapter) {
		noHdr = "no WebGPU adapter";
		return null;
	}
	const device = await adapter.requestDevice();
	const ctx = canvas.getContext("webgpu");
	if (!ctx) {
		noHdr = "no WebGPU canvas context";
		return null;
	}
	ctx.configure({device: device, format: "rgba16float", colorSpace: "display-p3",
		toneMapping: {mode: "extended"}, alphaMode: "opaque"});
	const conf = ctx.getConfiguration ? ctx.getConfiguration() : null;
	if (!conf || !conf.toneMapping || conf.toneMapping.mode !== "extended") {
		noHdr = "the canvas has no extended tone mapping (" + JSON.stringify(conf && conf.toneMapping) + ")";
		ctx.unconfigure();
		return null;
	}
	const module = device.createShaderModule({code: WGSL});
	const pipeline = device.createRenderPipeline({
		layout: "auto",
		vertex: {module: module, entryPoint: "vs"},
		fragment: {module: module, entryPoint: "fs", targets: [{format: "rgba16float"}]},
		primitive: {topology: "triangle-list"},
	});
	const sampler = device.createSampler({magFilter: "linear", minFilter: "linear"});
	const uniform = device.createBuffer({size: 16, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST});
	device.queue.writeBuffer(uniform, 0, new Float32Array([WHITE, WHITE, WHITE, 1]));
	let tex = null;
	let group = null;
	let lost = false;
	device.lost.then(() => {
		lost = true;
	});
	return {
		draw(src, w, h) {
			if (!tex || tex.width !== w || tex.height !== h) {
				if (tex) {
					tex.destroy();
				}
				canvas.width = w;
				canvas.height = h;
				tex = device.createTexture({size: [w, h], format: "rgba8unorm",
					usage: GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_DST | GPUTextureUsage.RENDER_ATTACHMENT});
				group = device.createBindGroup({layout: pipeline.getBindGroupLayout(0), entries: [
					{binding: 0, resource: sampler},
					{binding: 1, resource: tex.createView()},
					{binding: 2, resource: {buffer: uniform}},
				]});
			}
			device.queue.copyExternalImageToTexture({source: src}, {texture: tex}, [w, h]);
			const enc = device.createCommandEncoder();
			const pass = enc.beginRenderPass({colorAttachments: [{view: ctx.getCurrentTexture().createView(),
				loadOp: "clear", storeOp: "store", clearValue: [0, 0, 0, 1]}]});
			pass.setPipeline(pipeline);
			pass.setBindGroup(0, group);
			pass.draw(3);
			pass.end();
			device.queue.submit([enc.finish()]);
		},
		lost: () => lost,
	};
}

// ---------------------------------------------------------------------------------------------------
// The picture: a canvas over the stream, the size of the source; the mouse goes through it to PiKVM's.

const SOURCES = ["stream-video", "stream-canvas", "stream-image"];

function source() {
	for (const id of SOURCES) {
		const el = $(id);
		if (el && !el.classList.contains("hidden")) {
			const w = el.videoWidth || el.naturalWidth || el.width;
			const h = el.videoHeight || el.naturalHeight || el.height;
			return (w && h) ? {el: el, w: w, h: h} : null;
		}
	}
	return null;
}

const view = {canvas: null, renderer: null, kind: null, frame: 0};

function makeCanvas() {
	const c = document.createElement("canvas");
	c.className = "rs-hdr-canvas";
	// First in the box: PiKVM's own overlays (the keyboard hint) come later and stay on top.
	$("stream-box").prepend(c);
	return c;
}

function stopView() {
	if (view.frame) {
		cancelAnimationFrame(view.frame);
	}
	if (view.canvas) {
		view.canvas.remove();
	}
	Object.assign(view, {canvas: null, renderer: null, kind: null, frame: 0});
}

async function startView(kind) {
	if (view.kind === kind) {
		return true;
	}
	stopView();
	const canvas = makeCanvas();
	let renderer = null;
	try {
		renderer = (kind === "hdr") ? await gpuRenderer(canvas) : glRenderer(canvas);
	} catch (err) {
		console.warn("HDR input:", err);
	}
	if (!renderer) {
		canvas.remove();
		return false;
	}
	Object.assign(view, {canvas: canvas, renderer: renderer, kind: kind});
	const loop = () => {
		if (view.renderer !== renderer) {
			return;
		}
		if (renderer.lost()) {
			stopView();
			update();
			return;
		}
		const src = source();
		view.canvas.hidden = !src;
		if (src && !document.hidden) {
			try {
				renderer.draw(src.el, src.w, src.h);
			} catch (err) {
				view.canvas.hidden = true;
			}
		}
		view.frame = requestAnimationFrame(loop);
	};
	view.frame = requestAnimationFrame(loop);
	return true;
}

// ---------------------------------------------------------------------------------------------------
// The menu row and its states: off, hdr, offer, converted, unsupported.

const caps = {gl: null, hdr: null};

function probeGl() {
	const c = document.createElement("canvas");
	return !!c.getContext("webgl2");
}

async function probeHdr() {
	const c = document.createElement("canvas");
	try {
		if (await gpuRenderer(c)) {
			return true;
		}
	} catch (err) {
		noHdr = String(err);
	}
	console.info("HDR input: shown in SDR, " + noHdr);
	return false;
}

function el(tag, attrs, children) {
	const e = document.createElement(tag);
	Object.assign(e, attrs || {});
	for (const c of children || []) {
		e.append(c);
	}
	return e;
}

function buildRow() {
	const mode = $("stream-mode");
	if (!mode || $("stream-hdr")) {
		return false;
	}
	const input = el("input", {type: "checkbox", id: "stream-hdr-switch"});
	const label = el("label", {htmlFor: "stream-hdr-switch"}, [el("span", {className: "switch-inner"}), el("span", {className: "switch"})]);
	const row = el("tr", {id: "stream-hdr"}, [
		el("td", {textContent: t("hdr-label")}),
		el("td", {}, [el("div", {className: "rs-hdr-line"}, [
			el("div", {className: "switch-box"}, [input, label]),
			el("span", {className: "rs-hdr-tip", id: "stream-hdr-tip"}),
		])]),
	]);
	const convert = el("button", {type: "button", textContent: t("hdr-convert")});
	const undo = el("a", {href: "#", textContent: t("hdr-undo")});
	const msg = el("tr", {id: "stream-hdr-msg"}, [el("td", {colSpan: 2}, [
		el("div", {className: "rs-hdr-msg", id: "stream-hdr-shown"}, [
			el("span", {className: "rs-hdr-dot rs-hdr-ok"}), el("span", {textContent: t("hdr-shown")})]),
		el("div", {className: "rs-hdr-msg", id: "stream-hdr-offer"}, [
			el("span", {className: "rs-hdr-dot rs-hdr-warn"}),
			el("div", {}, [el("b", {textContent: t("hdr-offer-title")}), el("br"),
				el("span", {className: "rs-hdr-sub", textContent: t("hdr-offer-text")}), el("div", {className: "rs-hdr-btn"}, [convert])])]),
		el("div", {className: "rs-hdr-msg", id: "stream-hdr-converted"}, [
			el("span", {className: "rs-hdr-dot rs-hdr-info"}),
			el("span", {}, [t("hdr-converted") + " ", undo])]),
	])]);
	mode.after(row, msg);
	input.addEventListener("change", () => {
		store(KEY_ON, input.checked);
		update();
	});
	convert.addEventListener("click", () => {
		store(KEY_SDR, true);
		update();
	});
	undo.addEventListener("click", (ev) => {
		ev.preventDefault();
		store(KEY_SDR, false);
		update();
	});
	return true;
}

let updating = Promise.resolve();

function update() {
	updating = updating.then(apply, apply);
	return updating;
}

async function apply() {
	const on = stored(KEY_ON);
	if (caps.gl === null) {
		caps.gl = probeGl();
	}
	if (on && caps.hdr === null) {
		caps.hdr = await probeHdr();
	}
	const unsupported = !caps.gl && !caps.hdr;
	let state = "off";
	if (unsupported) {
		state = "unsupported";
	} else if (on) {
		state = caps.hdr ? "hdr" : (stored(KEY_SDR, true) ? "converted" : "offer");
	}
	if (state === "hdr" && !(await startView("hdr"))) {
		caps.hdr = false;
		state = stored(KEY_SDR, true) ? "converted" : "offer";
	}
	if (state === "converted" && !(await startView("sdr"))) {
		caps.gl = false;
		state = "unsupported";
	}
	if (state !== "hdr" && state !== "converted") {
		stopView();
	}
	const input = $("stream-hdr-switch");
	if (input) {
		input.checked = on && state !== "unsupported";
		input.disabled = state === "unsupported";
		$("stream-hdr-tip").textContent = t(state === "unsupported" ? "hdr-tip-no" : "hdr-tip");
		$("stream-hdr-msg").hidden = !["hdr", "offer", "converted"].includes(state);
		$("stream-hdr-shown").hidden = state !== "hdr";
		$("stream-hdr-offer").hidden = state !== "offer";
		$("stream-hdr-converted").hidden = state !== "converted";
	}
}

function style() {
	const s = document.createElement("style");
	s.textContent = `
canvas.rs-hdr-canvas { position: absolute; left: 0; top: 0; width: 100%; height: 100%; object-fit: contain;
	background-color: black; pointer-events: none; }
canvas.rs-hdr-canvas[hidden] { display: none; }
#stream-hdr-msg[hidden], .rs-hdr-msg[hidden] { display: none; }
.rs-hdr-line { display: flex; align-items: center; gap: 10px; }
.rs-hdr-tip { font-size: 12px; color: #8a8f96; }
.rs-hdr-msg { display: flex; align-items: flex-start; gap: 10px; padding: 8px 10px; margin: 2px 0 4px;
	border-radius: 6px; background-color: #2a2d31; line-height: 1.4; }
.rs-hdr-msg b { color: white; }
.rs-hdr-sub { font-size: 12px; color: #bfc4cb; }
.rs-hdr-btn { margin-top: 8px; }
.rs-hdr-dot { flex: none; width: 8px; height: 8px; margin-top: 5px; border-radius: 4px; }
.rs-hdr-ok { background-color: #5bd68a; }
.rs-hdr-warn { background-color: #f5a524; }
.rs-hdr-info { background-color: #7fb0d6; }
`;
	document.head.append(s);
}

function init() {
	if (!buildRow()) {
		return;
	}
	style();
	window.matchMedia("(dynamic-range: high)").addEventListener("change", () => {
		caps.hdr = null;
		stopView();
		update();
	});
	update();
}

if (document.readyState === "loading") {
	document.addEventListener("DOMContentLoaded", init);
} else {
	init();
}
