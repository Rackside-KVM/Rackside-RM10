/* A web request for root, as the canvas frame WebCode draws it: the page asked to add an SSH key or install an
 * image that is not verified, and the person at the device reads the code here and types it on that page.
 * The code comes from root's request file (webreq.c); it is never printed or logged. Locked, the code is not
 * shown: the PIN pad says a request waits (lock.c). */
#include <stdio.h>
#include <string.h>

#include "ui.h"

struct ui_web_ops ui_web_ops;

/* What the words column leaves next to the 44 px code, in px (the frame: 424 wide, the code 190, a 16 gap). */
#define TITLE_W 218
/* The subject line: the row, less the button (96) and the gap (12). */
#define SUBJECT_W 316

static struct {
	lv_obj_t *left, *title, *code, *subject, *comment;
} wc;
static struct web_request req;      /* kind WEB_NONE: none */
static bool filled;                 /* the labels hold this request */
static char refused[17];            /* the request refused here: hidden until another one comes */

/* Screens where a PIN or a Wi-Fi password is typed (or a join runs): a request waits until they are left. */
static bool entering(void)
{
	enum screen_id cur = ui_current();

	return cur == SCR_KEYBOARD || cur == SCR_JOINING || (cur == SCR_LOCK && !ui_locked());
}

/* Screens that show before anyone could read a code, or that nothing may cover. */
static bool covered(enum screen_id cur)
{
	return cur == SCR_BOOTING || cur == SCR_ERROR || cur == SCR_RESET;
}

enum web_view webcode_view(void)
{
	return web_view_of(&req, boot_seconds(), ui_locked(), entering(), refused);
}

bool webcode_active(void)
{
	enum web_view v = webcode_view();

	return v == WEB_VIEW_CODE || v == WEB_VIEW_NOTE;
}

/* The title is one line in the frame. "Instalar sem verificação?" does not fit at 22 px next to the code, so it
 * steps down (19, then 17 px) until it does. */
static void fit_title(void)
{
	const lv_font_t *sizes[] = { fonts.title, fonts.pin_title, fonts.action };
	lv_point_t size;
	size_t i;

	for (i = 0; i < sizeof(sizes) / sizeof(sizes[0]); i++) {
		lv_text_get_size(&size, lv_label_get_text(wc.title), sizes[i], 0, 0, LV_COORD_MAX, LV_TEXT_FLAG_NONE);
		if (size.x <= TITLE_W || i == sizeof(sizes) / sizeof(sizes[0]) - 1)
			break;
	}
	lv_obj_set_style_text_font(wc.title, sizes[i], 0);
}

static void wipe(void)
{
	if (!wc.code || !filled)
		return;
	lv_label_set_text(wc.code, "");
	lv_label_set_text(wc.subject, "");
	lv_label_set_text(wc.comment, "");
	filled = false;
}

static void fill(void)
{
	char buf[128];

	if (!wc.code || req.kind == WEB_NONE || filled)
		return;
	filled = true;
	lv_label_set_text(wc.title, tx(req.kind == WEB_SSH_KEY ? T_WEB_ADD_KEY : T_WEB_INSTALL));
	fit_title();
	format_code(buf, sizeof(buf), req.code);
	lv_label_set_text(wc.code, buf);
	web_subject(buf, sizeof(buf), &req);
	lv_label_set_text(wc.subject, buf);
	web_comment(buf, sizeof(buf), &req);
	lv_label_set_text(wc.comment, buf);
	lv_obj_set_hidden(wc.comment, !buf[0]);
	memset(buf, 0, sizeof(buf));
}

static void tick_left(void)
{
	char buf[16];

	if (!wc.left || req.kind == WEB_NONE)
		return;
	format_left(buf, sizeof(buf), web_left(&req, boot_seconds()));
	lv_label_set_text(wc.left, buf);
}

void webcode_update(const struct wifi_view *v)
{
	enum web_view view;
	enum screen_id cur = ui_current();
	bool changed = req.kind != v->web.kind || strcmp(req.id, v->web.id) || strcmp(req.code, v->web.code) ||
		       strcmp(req.fingerprint, v->web.fingerprint) || strcmp(req.comment, v->web.comment) ||
		       strcmp(req.sha256, v->web.sha256) || req.size != v->web.size;

	req = v->web;
	if (changed)
		filled = false;
	view = webcode_view();
	/* The code is on a label only while it may be shown: locked, or with no request, it is wiped. */
	if (view == WEB_VIEW_CODE)
		fill();
	else
		wipe();
	tick_left();
	lock_web_note(view == WEB_VIEW_NOTE);
	/* In front, but never over a PIN, a password or the screens before the first look. */
	if (view == WEB_VIEW_CODE && cur != SCR_WEB_CODE && !covered(cur))
		ui_show(SCR_WEB_CODE);
	else if (view != WEB_VIEW_CODE && cur == SCR_WEB_CODE)
		ui_show(ui_home());
}

/* Setup.c's ui_home: the code while a request waits and the screen is unlocked. */
bool webcode_home(void)
{
	bool show = webcode_view() == WEB_VIEW_CODE;

	/* Just unlocked: the screen loads before the next update, so it has its text already. */
	if (show)
		fill();
	return show;
}

static void refuse(lv_event_t *e)
{
	/* Hidden at once, even if the helper is slow: the page shows the end when root has dropped it. */
	snprintf(refused, sizeof(refused), "%s", req.id);
	if (ui_web_ops.refuse)
		ui_web_ops.refuse();
	ui_show(ui_home());
}

void webcode_build(void)
{
	lv_obj_t *scr = ui_screen(), *top, *tag, *mid, *words, *text, *bottom, *lines, *button, *label;

	lv_obj_set_style_pad_ver(scr, 12, 0);
	lv_obj_set_style_pad_hor(scr, 16, 0);
	ui_column(scr, 6);

	top = ui_box(scr);
	lv_obj_set_width(top, LV_PCT(100));
	ui_row(top, 10);
	lv_obj_set_flex_align(top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	tag = ui_label(top, fonts.label, C_ON_AMBER, 2, tx(T_WEB_REQUEST));
	lv_obj_set_style_bg_color(tag, lv_color_hex(C_AMBER), 0);
	lv_obj_set_style_bg_opa(tag, LV_OPA_COVER, 0);
	lv_obj_set_style_radius(tag, 3, 0);
	lv_obj_set_style_pad_ver(tag, 2, 0);
	lv_obj_set_style_pad_hor(tag, 8, 0);
	wc.left = ui_label(top, fonts.mono14, C_MUTED, 0, "");

	mid = ui_box(scr);
	lv_obj_set_width(mid, LV_PCT(100));
	lv_obj_set_flex_grow(mid, 1);
	ui_row(mid, 16);
	lv_obj_set_flex_align(mid, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	words = ui_box(mid);
	lv_obj_set_flex_grow(words, 1);
	ui_column(words, 4);
	wc.title = ui_label(words, fonts.title, C_INK, 0, "");
	text = ui_label(words, fonts.body15, C_MUTED, 0, tx(T_WEB_CODE_TEXT));
	lv_obj_set_width(text, 210);
	lv_label_set_long_mode(text, LV_LABEL_LONG_MODE_WRAP);
	wc.code = ui_label(mid, fonts.code, C_AMBER, 2, "");

	bottom = ui_box(scr);
	lv_obj_set_width(bottom, LV_PCT(100));
	ui_row(bottom, 12);
	lv_obj_set_flex_align(bottom, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	/* The frame has one line cut with an ellipsis. The fingerprint (or the image's hash) is never cut, and the
	 * key's comment, which a stranger could make long, gets a line of its own, cut at the end. */
	lines = ui_box(bottom);
	lv_obj_set_width(lines, SUBJECT_W);
	ui_column(lines, 2);
	wc.subject = ui_label(lines, fonts.mono14, C_SOFT, 0, "");
	wc.comment = ui_label(lines, fonts.mono14, C_MUTED, 0, "");
	lv_obj_set_width(wc.comment, SUBJECT_W);
	lv_obj_set_height(wc.comment, lv_font_get_line_height(fonts.mono14));
	lv_label_set_long_mode(wc.comment, LV_LABEL_LONG_MODE_DOTS);

	button = ui_box(bottom);
	lv_obj_set_height(button, 44);
	lv_obj_set_style_min_width(button, 96, 0);
	lv_obj_set_style_pad_hor(button, 14, 0);
	lv_obj_set_style_radius(button, 10, 0);
	lv_obj_set_style_bg_opa(button, LV_OPA_COVER, 0);
	lv_obj_set_style_bg_color(button, lv_color_hex(C_CARD), 0);
	lv_obj_set_style_bg_color(button, lv_color_hex(0x22201E), LV_STATE_PRESSED);
	lv_obj_set_style_border_color(button, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_border_width(button, 1, 0);
	lv_obj_set_layout(button, LV_LAYOUT_FLEX);
	lv_obj_set_flex_align(button, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	lv_obj_set_clickable(button, true);
	lv_obj_add_event_cb(button, refuse, LV_EVENT_CLICKED, NULL);
	label = ui_label(button, fonts.grotesk16, C_INK, 0, tx(T_WEB_REFUSE));
	(void)label;

	ui_register(SCR_WEB_CODE, scr);
	filled = false;
	if (webcode_view() == WEB_VIEW_CODE)
		fill();
	tick_left();
}
