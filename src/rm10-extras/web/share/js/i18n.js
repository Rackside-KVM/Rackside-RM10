// Language of the device's own pages, taken from the browser: a "pt" among navigator.languages gives
// Brazilian Portuguese, anything else English. There is no switch on the page.
//
// The English text stays in the HTML, so a page without script reads in English. Each page brings a
// dictionary {en: {key: text}, pt: {key: text}} to init():
//   data-i18n="key"                      the element's text (on an element with children: its first text)
//   data-i18n-attr="placeholder:key;title:key"   attributes
//   t("key", a, b)                        a string built in JS; {0} and {1} in the text take the arguments

function pick() {
	const codes = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language || ""];
	return codes.some((code) => /^pt(-|_|$)/i.test(code)) ? "pt" : "en";
}

export const lang = pick();
const words = {en: {}, pt: {}};

// Adds a dictionary; a page and the shared scripts it loads each add their own.
export function add(dict) {
	Object.assign(words.en, dict.en);
	Object.assign(words.pt, dict.pt);
}

export function t(key, ...args) {
	const text = words[lang][key] ?? words.en[key] ?? key;
	return text.replace(/\{(\d+)\}/g, (all, i) => (args[i] === undefined ? all : String(args[i])));
}

function setText(node, text) {
	if (!node.children.length) {
		node.textContent = text;
		return;
	}
	// Text with markup around it (a label with its input, a sentence with a bold name): only the first text.
	for (const child of node.childNodes) {
		if (child.nodeType === Node.TEXT_NODE && child.data.trim()) {
			const [, before, after] = child.data.match(/^(\s*)[\s\S]*?(\s*)$/);
			child.data = before + text + after;
			return;
		}
	}
}

// Translates what the HTML marks, inside root.
export function translate(root) {
	if (lang === "en") {
		return;
	}
	for (const node of root.querySelectorAll("[data-i18n]")) {
		setText(node, t(node.dataset.i18n));
	}
	for (const node of root.querySelectorAll("[data-i18n-attr]")) {
		for (const pair of node.dataset.i18nAttr.split(";")) {
			const [name, key] = pair.split(":");
			node.setAttribute(name.trim(), t(key.trim()));
		}
	}
}

// For a page's main.js, at the top: the page is already parsed when a module runs.
export function init(dict) {
	add(dict);
	document.documentElement.lang = (lang === "pt" ? "pt-BR" : "en");
	translate(document);
}
