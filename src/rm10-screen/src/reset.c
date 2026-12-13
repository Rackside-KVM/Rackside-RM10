/* Factory reset, as the canvas board ResetHold draws it: while the reset button is held, the seconds left;
 * at 10 s, erasing (reset-button.service does it and restarts). */
#include <stdio.h>

#include "ui.h"

static struct {
	lv_obj_t *title, *text, *big, *fill;
} rs;

void reset_update(uint32_t held_ms)
{
	char buf[8];
	bool going = held_ms >= RESET_HOLD_MS;
	uint32_t left = going ? 0 : (RESET_HOLD_MS - held_ms + 999) / 1000;

	if (!rs.big)
		return;
	lv_label_set_text(rs.title, tx(going ? T_ERASING : T_KEEP_HOLDING));
	lv_label_set_text(rs.text, tx(going ? T_ERASING_TEXT : T_KEEP_HOLDING_TEXT));
	snprintf(buf, sizeof(buf), "%u", (unsigned)left);
	lv_label_set_text(rs.big, going ? "" : buf);
	lv_obj_set_width(rs.fill, LV_PCT(going ? 100 : (int32_t)((RESET_HOLD_MS - left * 1000) / 100)));
}

void reset_stuck(void)
{
	if (!rs.big)
		return;
	lv_label_set_text(rs.title, tx(T_RESET_STUCK));
	lv_label_set_text(rs.text, tx(T_RESET_STUCK_TEXT));
	lv_label_set_text(rs.big, "");
}

void reset_incomplete(void)
{
	if (!rs.big)
		return;
	lv_label_set_text(rs.title, tx(T_RESET_INCOMPLETE));
	lv_label_set_text(rs.text, tx(T_RESET_INCOMPLETE_TEXT));
	lv_label_set_text(rs.big, "");
	lv_obj_set_width(rs.fill, 0);
}

void reset_build(void)
{
	lv_obj_t *scr = ui_screen(), *top, *tag, *mid, *words, *track;

	lv_obj_set_style_pad_ver(scr, 12, 0);
	lv_obj_set_style_pad_hor(scr, 16, 0);
	ui_column(scr, 6);

	top = ui_box(scr);
	lv_obj_set_width(top, LV_PCT(100));
	ui_row(top, 10);
	lv_obj_set_flex_align(top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	tag = ui_label(top, fonts.label, C_ON_AMBER, 2, tx(T_FACTORY_RESET));
	lv_obj_set_style_bg_color(tag, lv_color_hex(C_RED), 0);
	lv_obj_set_style_bg_opa(tag, LV_OPA_COVER, 0);
	lv_obj_set_style_radius(tag, 3, 0);
	lv_obj_set_style_pad_ver(tag, 2, 0);
	lv_obj_set_style_pad_hor(tag, 8, 0);
	ui_label(top, fonts.mono14, C_MUTED, 1, tx(T_RESET_BUTTON));

	mid = ui_box(scr);
	lv_obj_set_width(mid, LV_PCT(100));
	lv_obj_set_flex_grow(mid, 1);
	ui_row(mid, 16);
	lv_obj_set_flex_align(mid, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	words = ui_box(mid);
	lv_obj_set_flex_grow(words, 1);
	ui_column(words, 4);
	rs.title = ui_label(words, fonts.title, C_INK, 0, "");
	rs.text = ui_label(words, fonts.body15, C_MUTED, 0, "");
	lv_obj_set_width(rs.text, 290);
	lv_label_set_long_mode(rs.text, LV_LABEL_LONG_MODE_WRAP);
	rs.big = ui_label(mid, fonts.clock, C_RED, 0, "");
	lv_obj_set_width(rs.big, 96);
	lv_obj_set_style_text_align(rs.big, LV_TEXT_ALIGN_CENTER, 0);

	track = ui_box(scr);
	lv_obj_set_size(track, LV_PCT(100), 6);
	lv_obj_set_style_radius(track, 3, 0);
	lv_obj_set_style_bg_color(track, lv_color_hex(C_OFF), 0);
	lv_obj_set_style_bg_opa(track, LV_OPA_COVER, 0);
	rs.fill = ui_box(track);
	lv_obj_set_size(rs.fill, 0, 6);
	lv_obj_set_style_radius(rs.fill, 3, 0);
	lv_obj_set_style_bg_color(rs.fill, lv_color_hex(C_RED), 0);
	lv_obj_set_style_bg_opa(rs.fill, LV_OPA_COVER, 0);

	reset_update(0);
	ui_register(SCR_RESET, scr);
}
