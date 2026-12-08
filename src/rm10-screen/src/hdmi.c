/*
 * HDMI input and its live preview. Layout follows the design canvas boards Hdmi and HdmiPreview; the
 * live state copies the app's session rail (steady green LED, LIVE in amber mono 11).
 */
#include <stdio.h>
#include <string.h>

/* The image cache is not in lvgl.h: the frame changes in place, so its cached copy goes. */
#include "src/misc/cache/instance/lv_image_cache.h"

#include "icons.h"
#include "preview.h"
#include "ui.h"

struct ui_preview_ops ui_preview_ops;

static struct {
	lv_obj_t *signal_led, *signal, *res, *hz, *watch_led, *watching, *out, *preview, *preview_label;
	bool can_preview;
} hd;

static struct {
	lv_obj_t *img, *led, *rate, *w, *h, *hz;
	lv_image_dsc_t dsc;
	unsigned seq;
	uint32_t frames[2];         /* the rate shown: frames in the last second */
	uint32_t since;
	int count;
} pv;

static uint32_t picture[PREVIEW_W * PREVIEW_H];

/* ---- HDMI input ---- */

static lv_obj_t *card(lv_obj_t *parent, const char *label, lv_obj_t **value_row)
{
	lv_obj_t *c = ui_card(parent), *row;

	lv_obj_set_height(c, LV_PCT(100));
	lv_obj_set_flex_grow(c, 1);
	lv_obj_set_style_radius(c, 10, 0);
	lv_obj_set_style_pad_ver(c, 7, 0);
	lv_obj_set_style_pad_hor(c, 10, 0);
	ui_column(c, 2);
	ui_label(c, fonts.label, C_MUTED, 2, label);
	row = ui_box(c);
	lv_obj_set_width(row, LV_PCT(100));
	ui_row(row, 8);
	*value_row = row;
	return c;
}

static void open_preview(lv_event_t *e)
{
	if (hd.can_preview)
		ui_show(SCR_HDMI_PREVIEW);
}

static void build_input(void)
{
	lv_obj_t *scr, *content, *head, *sig, *res, *cards, *row, *b;

	content = ui_back_screen(&scr, SCR_PANEL);
	ui_column(content, 6);

	head = ui_box(content);
	lv_obj_set_width(head, LV_PCT(100));
	ui_row(head, 10);
	lv_obj_set_flex_align(head, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	ui_label(head, fonts.title, C_INK, 0, tx(T_HDMI_INPUT));
	sig = ui_box(head);
	ui_row(sig, 7);
	hd.signal_led = ui_led(sig, LED_OFF);
	hd.signal = ui_label(sig, fonts.label, C_SOFT, 1, "");

	res = ui_box(content);
	lv_obj_set_width(res, LV_PCT(100));
	ui_row(res, 10);
	lv_obj_set_flex_align(res, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_END);
	hd.res = ui_label(res, fonts.big, C_INK, 0, "");
	hd.hz = ui_label(res, fonts.mono16, C_MUTED, 0, "");
	lv_obj_set_style_pad_bottom(hd.hz, 7, 0);

	cards = ui_box(content);
	lv_obj_set_width(cards, LV_PCT(100));
	lv_obj_set_flex_grow(cards, 1);
	ui_row(cards, 6);
	card(cards, tx(T_WATCHING), &row);
	hd.watch_led = ui_led(row, LED_AMBER);
	hd.watching = ui_label(row, fonts.body18, C_INK, 0, "");
	card(cards, tx(T_HDMI_OUT), &row);
	hd.out = ui_label(row, fonts.body18, C_AMBER, 0, "");

	b = ui_box(cards);
	lv_obj_set_height(b, LV_PCT(100));
	lv_obj_set_flex_grow(b, 1);
	lv_obj_set_style_radius(b, 10, 0);
	lv_obj_set_style_bg_opa(b, LV_OPA_COVER, 0);
	ui_column(b, 2);
	lv_obj_set_flex_align(b, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	lv_obj_set_clickable(b, true);
	lv_obj_add_event_cb(b, open_preview, LV_EVENT_CLICKED, NULL);
	hd.preview = b;
	icon_create(b, ICON_PREVIEW, 22, C_ON_AMBER, 2.2f);
	hd.preview_label = ui_label(b, fonts.action, C_ON_AMBER, 0, tx(T_PREVIEW));

	ui_register(SCR_HDMI, scr);
}

static void update_input(const struct state *st)
{
	char buf[48];
	bool on = st->hdmi_signal && st->hdmi_width > 0;

	ui_led_set(hd.signal_led, on ? LED_GREEN : LED_OFF);
	lv_label_set_text(hd.signal, tx(on ? T_SIGNAL : T_NO_SIGNAL));
	if (on)
		snprintf(buf, sizeof(buf), "%d × %d", st->hdmi_width, st->hdmi_height);
	else
		snprintf(buf, sizeof(buf), "—");
	lv_label_set_text(hd.res, buf);
	if (on && st->hdmi_hz > 0)
		snprintf(buf, sizeof(buf), "%d Hz", st->hdmi_hz);
	else
		buf[0] = '\0';
	lv_label_set_text(hd.hz, buf);
	if (st->watching >= 0)
		snprintf(buf, sizeof(buf), "%d", st->watching);
	else
		snprintf(buf, sizeof(buf), "…");
	lv_label_set_text(hd.watching, buf);
	ui_led_set(hd.watch_led, st->watching > 0 ? LED_AMBER : LED_OFF);
	if (st->hdmi_out_known) {
		lv_label_set_text(hd.out, tx(st->hdmi_out_open ? T_OUT_OPEN : T_OUT_CLOSED));
		lv_obj_set_style_text_color(hd.out, lv_color_hex(st->hdmi_out_open ? C_INK : C_AMBER), 0);
	} else {
		lv_label_set_text(hd.out, "…");
	}
	/* Without a signal there is nothing to show: the button goes off. */
	hd.can_preview = on && ui_preview_ops.want;
	lv_obj_set_style_bg_color(hd.preview, lv_color_hex(hd.can_preview ? C_AMBER : C_SELECTED), 0);
	lv_obj_set_style_text_color(hd.preview_label, lv_color_hex(hd.can_preview ? C_ON_AMBER : 0x6E6A63), 0);
	icon_set_color(lv_obj_get_child(hd.preview, 0), hd.can_preview ? C_ON_AMBER : 0x6E6A63);

	/* The preview's side column. */
	if (on) {
		snprintf(buf, sizeof(buf), "%d", st->hdmi_width);
		lv_label_set_text(pv.w, buf);
		snprintf(buf, sizeof(buf), "×%d", st->hdmi_height);
		lv_label_set_text(pv.h, buf);
	} else {
		lv_label_set_text(pv.w, "—");
		lv_label_set_text(pv.h, "");
	}
	if (on && st->hdmi_hz > 0)
		snprintf(buf, sizeof(buf), "%d Hz", st->hdmi_hz);
	else
		buf[0] = '\0';
	lv_label_set_text(pv.hz, buf);
}

/* ---- live preview ---- */

static void preview_shown(lv_event_t *e)
{
	memset(picture, 0, sizeof(picture));
	lv_image_cache_drop(&pv.dsc);
	lv_obj_invalidate(pv.img);
	pv.count = 0;
	pv.since = lv_tick_get();
	pv.seq = 0;
	ui_led_set(pv.led, LED_OFF);
	lv_label_set_text(pv.rate, "");
	if (ui_preview_ops.want)
		ui_preview_ops.want(true);
}

static void preview_hidden(lv_event_t *e)
{
	if (ui_preview_ops.want)
		ui_preview_ops.want(false);
}

static void build_preview(void)
{
	lv_obj_t *scr = ui_screen(), *back, *side;

	lv_obj_set_style_bg_color(scr, lv_color_hex(0x000000), 0);
	ui_row(scr, 0);
	lv_obj_set_flex_align(scr, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);

	back = ui_box(scr);
	lv_obj_set_size(back, 60, SCREEN_H);
	lv_obj_set_style_bg_color(back, lv_color_hex(C_CARD), 0);
	lv_obj_set_style_bg_opa(back, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(back, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_border_width(back, 1, 0);
	lv_obj_set_style_border_side(back, LV_BORDER_SIDE_RIGHT, 0);
	ui_pressable(back);
	lv_obj_set_layout(back, LV_LAYOUT_FLEX);
	lv_obj_set_flex_align(back, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	icon_create(back, ICON_BACK, 26, C_INK, 2.2f);
	ui_go_on_click(back, SCR_HDMI);

	pv.dsc.header.magic = LV_IMAGE_HEADER_MAGIC;
	pv.dsc.header.cf = LV_COLOR_FORMAT_XRGB8888;
	pv.dsc.header.w = PREVIEW_W;
	pv.dsc.header.h = PREVIEW_H;
	pv.dsc.header.stride = PREVIEW_W * 4;
	pv.dsc.data_size = sizeof(picture);
	pv.dsc.data = (const uint8_t *)picture;
	pv.img = lv_image_create(scr);
	lv_image_set_src(pv.img, &pv.dsc);
	lv_obj_set_size(pv.img, PREVIEW_W, PREVIEW_H);

	side = ui_box(scr);
	lv_obj_set_height(side, SCREEN_H);
	lv_obj_set_flex_grow(side, 1);
	lv_obj_set_style_bg_color(side, lv_color_hex(C_GROUND), 0);
	lv_obj_set_style_bg_opa(side, LV_OPA_COVER, 0);
	lv_obj_set_style_pad_ver(side, 12, 0);
	lv_obj_set_style_pad_hor(side, 4, 0);
	ui_column(side, 4);
	lv_obj_set_flex_align(side, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	pv.led = ui_led(side, LED_OFF);
	lv_obj_set_size(pv.led, 7, 7);
	ui_label(side, fonts.tiny, C_AMBER, 1, tx(T_LIVE));
	pv.rate = ui_label(side, fonts.mono12, C_MUTED, 0, "");
	lv_obj_set_flex_grow(ui_box(side), 1);
	ui_label(side, fonts.small, C_DIM, 1, tx(T_INPUT));
	pv.w = ui_label(side, fonts.mono14, C_INK, 0, "");
	pv.h = ui_label(side, fonts.mono14, C_INK, 0, "");
	pv.hz = ui_label(side, fonts.mono14, C_MUTED, 0, "");

	lv_obj_add_event_cb(scr, preview_shown, LV_EVENT_SCREEN_LOAD_START, NULL);
	lv_obj_add_event_cb(scr, preview_hidden, LV_EVENT_SCREEN_UNLOAD_START, NULL);
	ui_register(SCR_HDMI_PREVIEW, scr);
}

void hdmi_tick(void)
{
	char buf[16];
	uint32_t now;

	if (ui_current() != SCR_HDMI_PREVIEW || !ui_preview_ops.take)
		return;
	if (ui_preview_ops.take(picture, &pv.seq)) {
		lv_image_cache_drop(&pv.dsc);
		lv_obj_invalidate(pv.img);
		ui_led_set(pv.led, LED_GREEN);
		pv.count++;
	}
	now = lv_tick_get();
	if (now - pv.since >= 2000) {
		/* Frames a second over the last 2 s, the rate the screen actually gets. */
		snprintf(buf, sizeof(buf), "%d fps", (pv.count + 1) / 2);
		lv_label_set_text(pv.rate, pv.count ? buf : "");
		if (!pv.count)
			ui_led_set(pv.led, LED_OFF);
		pv.count = 0;
		pv.since = now;
	}
}

void hdmi_build(void)
{
	build_preview();
	build_input();
}

void hdmi_update(const struct state *st)
{
	update_input(st);
}
