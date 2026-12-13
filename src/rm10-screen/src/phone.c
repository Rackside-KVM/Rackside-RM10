/* The setup by phone, as the canvas boards SetupWifi (step 1) and SetupPage (step 2) draw it. Step 1 shows the
 * device's own Wi-Fi as the standard join QR code, with its name and password; once a phone is on it, step 2
 * shows the setup page's address. The close strip turns the own Wi-Fi off. A join started from the page
 * moves to the joining screens (setup.c). */
#include <stdio.h>
#include <string.h>

#include "icons.h"
#include "ui.h"

/* The Wi-Fi code is version 4 (33 modules) with the 14-character password: 132 px keeps each module at 4 px.
 * The box adds 8 px (two modules) of quiet zone on each side, and fits the 156 px the screen leaves (180 minus
 * 12 + 12), with 8 px to spare. Beside it the text column is 456 - 60 - 2 * 12 - 148 - 8 = 216 px: the English
 * title "Join with your phone" (210 px) and "Scan with the phone camera." (207 px) stay on one line. */
#define QR_BOX 148
#define QR_SIZE 132

struct ui_phone_ops ui_phone_ops;

static struct {
	lv_obj_t *box, *qr, *spin, *fail, *led, *step, *title, *text, *keys, *name, *pass, *page_row, *page;
	char shown[160];         /* the QR code's text now, to redraw only on a change */
	enum screen_id back_to;
	bool was_on;
} ph = { .back_to = SCR_COUNT };

static void close_clicked(lv_event_t *e)
{
	(void)e;
	if (ui_phone_ops.set)
		ui_phone_ops.set(false);
	phone_leave();
}

void phone_leave(void)
{
	enum screen_id to = ph.back_to;

	ph.was_on = false;
	ph.shown[0] = '\0';
	ui_show(to == SCR_COUNT || to == SCR_OFFLINE || to == SCR_MAIN ? ui_home() : to);
}

void phone_open(enum screen_id back_to)
{
	ph.back_to = back_to;
	ph.was_on = false;
	if (ui_phone_ops.set)
		ui_phone_ops.set(true);
	ui_show(SCR_PHONE);
}

/* With no code to show (the device's Wi-Fi still starting, or it failed), the box goes dark, as on the board
 * SetupWifi: a white square with nothing in it looked broken. */
static void box_light(bool light)
{
	lv_obj_set_style_bg_color(ph.box, lv_color_hex(light ? C_INK : C_CARD), 0);
	lv_obj_set_style_border_width(ph.box, light ? 0 : 1, 0);
}

static void qr_show(const char *text)
{
	box_light(text[0] != '\0');
	if (!strcmp(text, ph.shown))
		return;
	snprintf(ph.shown, sizeof(ph.shown), "%s", text);
	if (text[0]) {
		lv_qrcode_update(ph.qr, text, (uint32_t)strlen(text));
		lv_obj_set_hidden(ph.qr, false);
	} else {
		lv_obj_set_hidden(ph.qr, true);
	}
}

/* A key and its value; returns the key's label. */
static lv_obj_t *key_row(lv_obj_t *parent, const char *key, lv_obj_t **value)
{
	lv_obj_t *row = ui_box(parent), *label;

	ui_row(row, 10);
	lv_obj_set_flex_align(row, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_END);
	label = ui_label(row, fonts.label, C_DIM, 2, key);
	*value = ui_label(row, fonts.mono16_bold, C_INK, 0, "");
	return label;
}

void phone_build(void)
{
	lv_obj_t *scr, *content, *back, *box, *col, *tag, *spacer;
	lv_obj_t *k1, *k2;
	int32_t key_w;

	content = ui_back_screen(&scr, SCR_COUNT);
	/* The strip closes here: an X in place of the back chevron. */
	back = lv_obj_get_child(scr, 0);
	lv_obj_clean(back);
	icon_create(back, ICON_CLOSE, 26, C_INK, 2.2f);
	lv_obj_add_event_cb(back, close_clicked, LV_EVENT_CLICKED, NULL);

	lv_obj_set_style_pad_ver(content, 12, 0);
	lv_obj_set_style_pad_hor(content, 12, 0);
	ui_row(content, 8);
	lv_obj_set_flex_align(content, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);

	box = ui_box(content);
	lv_obj_set_size(box, QR_BOX, QR_BOX);
	lv_obj_set_style_pad_all(box, (QR_BOX - QR_SIZE) / 2, 0);
	lv_obj_set_style_bg_color(box, lv_color_hex(C_INK), 0);
	lv_obj_set_style_bg_opa(box, LV_OPA_COVER, 0);
	lv_obj_set_style_radius(box, 4, 0);
	lv_obj_set_style_border_color(box, lv_color_hex(C_LINE), 0);
	ph.box = box;
	ph.qr = lv_qrcode_create(box);
	lv_qrcode_set_size(ph.qr, QR_SIZE);
	lv_qrcode_set_dark_color(ph.qr, lv_color_hex(C_GROUND));
	lv_qrcode_set_light_color(ph.qr, lv_color_hex(C_INK));
	lv_obj_set_hidden(ph.qr, true);
	/* Starting: an amber spinner. Failed: the Wi-Fi icon in red. Both sit over the hidden code. */
	ph.spin = ui_spinner(box, 36, 4);
	lv_obj_set_floating(ph.spin, true);
	lv_obj_center(ph.spin);
	ph.fail = icon_create(box, ICON_WIFI, 40, C_RED, 2.0f);
	lv_obj_set_floating(ph.fail, true);
	lv_obj_center(ph.fail);
	lv_obj_set_hidden(ph.fail, true);
	box_light(false);

	col = ui_box(content);
	lv_obj_set_flex_grow(col, 1);
	lv_obj_set_height(col, LV_PCT(100));
	ui_column(col, 5);

	tag = ui_box(col);
	ui_row(tag, 8);
	lv_obj_set_flex_align(tag, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	ph.led = ui_led(tag, LED_GREEN);
	ph.step = ui_label(tag, fonts.label, C_MUTED, 2, "");
	/* The board's -0.02em: without it "Join with your phone" runs past the edge. */
	ph.title = ui_label(col, fonts.title, C_INK, -1, "");
	ph.text = ui_label(col, fonts.body15, C_MUTED, 0, "");
	lv_obj_set_width(ph.text, LV_PCT(100));
	lv_label_set_long_mode(ph.text, LV_LABEL_LONG_MODE_WRAP);
	spacer = ui_box(col);
	lv_obj_set_flex_grow(spacer, 1);

	ph.keys = ui_box(col);
	ui_column(ph.keys, 4);
	k1 = key_row(ph.keys, tx(T_PHONE_NAME), &ph.name);
	k2 = key_row(ph.keys, tx(T_PHONE_PASS), &ph.pass);
	/* Both values start in one column, as in the board's grid: the keys take the wider one's width. */
	lv_obj_update_layout(k1);
	key_w = LV_MAX(lv_obj_get_width(k1), lv_obj_get_width(k2));
	lv_obj_set_width(k1, key_w);
	lv_obj_set_width(k2, key_w);
	ph.page_row = ui_box(col);
	ui_row(ph.page_row, 10);
	lv_obj_set_flex_align(ph.page_row, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_END);
	ui_label(ph.page_row, fonts.label, C_DIM, 2, tx(T_PHONE_PAGE));
	ph.page = ui_label(ph.page_row, fonts.mono16_bold, C_INK, 0, "");

	ph.shown[0] = '\0';
	ui_register(SCR_PHONE, scr);
}

void phone_update(const struct wifi_view *v)
{
	char qr[160], page[32];
	bool step2 = v->phone.on && v->phone.phones > 0;
	size_t n;

	if (!ph.qr)
		return;
	lv_obj_set_hidden(ph.led, !step2);
	lv_label_set_text(ph.step, tx(step2 ? T_PHONE_STEP2 : T_PHONE_STEP1));
	lv_label_set_text(ph.title, tx(step2 ? T_PHONE_PICK : T_PHONE_JOIN));
	lv_obj_set_hidden(ph.keys, step2 || !v->phone.on);
	lv_obj_set_hidden(ph.page_row, !step2);
	if (!v->phone.on) {
		lv_label_set_text(ph.text, tx(v->phone.failed ? (v->phone.clash ? T_PHONE_CLASH : T_PHONE_FAILED) : T_PHONE_STARTING));
		qr_show("");
		lv_obj_set_hidden(ph.spin, v->phone.failed);
		lv_obj_set_hidden(ph.fail, !v->phone.failed);
	} else if (step2) {
		/* "http://10.42.0.1/" in the code; the address alone on the screen, which a browser takes as is. */
		snprintf(page, sizeof(page), "%s", strncmp(v->phone.page, "http://", 7) ? v->phone.page : v->phone.page + 7);
		n = strlen(page);
		if (n > 1 && page[n - 1] == '/')
			page[n - 1] = '\0';
		lv_obj_set_hidden(ph.spin, true);
		lv_obj_set_hidden(ph.fail, true);
		lv_label_set_text(ph.text, tx(T_PHONE_JOINED));
		lv_label_set_text(ph.page, page);
		qr_show(v->phone.page);
	} else {
		lv_obj_set_hidden(ph.spin, true);
		lv_obj_set_hidden(ph.fail, true);
		lv_label_set_text(ph.text, tx(T_PHONE_SCAN));
		lv_label_set_text(ph.name, v->phone.ssid);
		lv_label_set_text(ph.pass, v->phone.password);
		wifi_qr_text(qr, sizeof(qr), v->phone.ssid, v->phone.password);
		qr_show(qr);
	}

	/* Closed on its own (10 minutes, or after a join): nothing left to show here. */
	if (v->phone.on)
		ph.was_on = true;
	else if (ph.was_on && !v->phone.busy && ui_current() == SCR_PHONE)
		phone_leave();
}
