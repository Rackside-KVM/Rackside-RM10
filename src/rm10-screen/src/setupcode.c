/* The first web password's code, as the canvas board SetupCode draws it: whoever is at the setup page
 * proves they are at the device by typing it. Shown in front while the page waits (ui_home). */
#include <stdio.h>
#include <string.h>

#include "ui.h"

static struct {
	lv_obj_t *left, *code, *url;
} sc;

void setup_code_update(const struct wifi_view *v)
{
	char buf[64];
	int min = (v->setup_left + 59) / 60;

	if (!sc.code)
		return;
	if (v->setup_code[0]) {
		snprintf(buf, sizeof(buf), "%.3s %.3s", v->setup_code, v->setup_code + 3);
		lv_label_set_text(sc.code, buf);
		snprintf(buf, sizeof(buf), "%d min", min > 0 ? min : 1);
		lv_label_set_text(sc.left, buf);
	} else {
		lv_label_set_text(sc.code, "");
		lv_label_set_text(sc.left, "");
	}
}

/* The address comes with the device state, the code with the extras' view. */
void setup_code_address(const char *address)
{
	char buf[80];

	if (!sc.url)
		return;
	snprintf(buf, sizeof(buf), "https://%s/setup", address[0] ? address : "…");
	lv_label_set_text(sc.url, buf);
}

void setup_code_build(void)
{
	lv_obj_t *scr = ui_screen(), *top, *tag, *mid, *words, *text;

	lv_obj_set_style_pad_ver(scr, 12, 0);
	lv_obj_set_style_pad_hor(scr, 16, 0);
	ui_column(scr, 6);

	top = ui_box(scr);
	lv_obj_set_width(top, LV_PCT(100));
	ui_row(top, 10);
	lv_obj_set_flex_align(top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	tag = ui_label(top, fonts.label, C_ON_AMBER, 2, tx(T_WEB_SETUP));
	lv_obj_set_style_bg_color(tag, lv_color_hex(C_AMBER), 0);
	lv_obj_set_style_bg_opa(tag, LV_OPA_COVER, 0);
	lv_obj_set_style_radius(tag, 3, 0);
	lv_obj_set_style_pad_ver(tag, 2, 0);
	lv_obj_set_style_pad_hor(tag, 8, 0);
	sc.left = ui_label(top, fonts.mono14, C_MUTED, 0, "");

	mid = ui_box(scr);
	lv_obj_set_width(mid, LV_PCT(100));
	lv_obj_set_flex_grow(mid, 1);
	ui_row(mid, 16);
	lv_obj_set_flex_align(mid, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	words = ui_box(mid);
	lv_obj_set_flex_grow(words, 1);
	ui_column(words, 4);
	ui_label(words, fonts.title, C_INK, 0, tx(T_SETUP_CODE));
	text = ui_label(words, fonts.body15, C_MUTED, 0, tx(T_SETUP_CODE_TEXT));
	lv_obj_set_width(text, 210);
	lv_label_set_long_mode(text, LV_LABEL_LONG_MODE_WRAP);
	sc.code = ui_label(mid, fonts.code, C_AMBER, 2, "");

	sc.url = ui_label(scr, fonts.mono15, C_SOFT, 0, "");

	ui_register(SCR_SETUP_CODE, scr);
}
