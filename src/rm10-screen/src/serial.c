/* Serial console: the switch of the canvas board Serial. It changes the console only when the screen has
 * a PIN (then nobody gets here without it); without one, it shows the state and says where to set one. */
#include "icons.h"
#include "ui.h"

struct ui_serial_ops ui_serial_ops;

static struct {
	lv_obj_t *head, *led, *title, *detail, *track, *knob, *spin;
	struct wifi_view v;
	bool have;
} sr;

static bool can_change(void)
{
	return sr.have && sr.v.serial.known && !sr.v.serial.forced && !sr.v.serial.busy &&
	       sr.v.serial.root_password && settings_has_pin(ui_settings());
}

static void refresh(void)
{
	bool on = sr.have && sr.v.serial.on;
	bool known = sr.have && sr.v.serial.known, waiting = !known || sr.v.serial.busy;
	enum text detail;

	if (!sr.title)
		return;
	if (!sr.have || !sr.v.serial.known)
		detail = T_SERIAL_UNKNOWN;
	else if (sr.v.serial.busy)
		detail = T_SERIAL_CHANGING;
	else if (sr.v.serial.forced)
		detail = T_SERIAL_FORCED;
	else if (!sr.v.serial.root_password)
		detail = T_SERIAL_NO_ROOT;
	else if (!settings_has_pin(ui_settings()))
		detail = T_SERIAL_NO_PIN;
	else
		detail = on ? T_SERIAL_ON_HINT : T_SERIAL_OFF_HINT;
	lv_label_set_text(sr.title, tx(on ? T_SERIAL_ON : T_SERIAL_OFF));
	lv_label_set_text(sr.detail, tx(detail));
	ui_led_set(sr.led, on ? LED_GREEN : LED_OFF);
	lv_obj_set_style_bg_color(sr.track, lv_color_hex(on ? C_AMBER : C_OFF), 0);
	lv_obj_set_style_bg_color(sr.knob, lv_color_hex(on ? 0xFFFFFF : C_INK), 0);
	lv_obj_align(sr.knob, on ? LV_ALIGN_RIGHT_MID : LV_ALIGN_LEFT_MID, on ? -3 : 3, 0);
	lv_obj_set_style_opa(sr.track, can_change() ? LV_OPA_COVER : LV_OPA_50, 0);
	/* Reading: no ON or OFF before the state is known. Reading or changing: a spinner holds the switch's place
	 * (canvas board Serial, wait reading and changing). */
	lv_obj_set_hidden(sr.head, !known);
	lv_obj_set_hidden(sr.track, waiting);
	lv_obj_set_hidden(sr.spin, !waiting);
	panel_serial_led(on);
}

static void toggled(lv_event_t *e)
{
	if (!can_change() || !ui_serial_ops.set)
		return;
	ui_serial_ops.set(!sr.v.serial.on);
	sr.v.serial.busy = true;
	refresh();
}

void serial_build(void)
{
	lv_obj_t *scr, *content, *card, *text, *row, *warn, *l;

	content = ui_back_screen(&scr, SCR_PANEL);
	lv_obj_set_style_pad_ver(content, 9, 0);
	ui_column(content, 7);
	ui_label(content, fonts.title, C_INK, 0, tx(T_SERIAL_TITLE));

	card = ui_card(content);
	lv_obj_set_width(card, LV_PCT(100));
	lv_obj_set_style_radius(card, 10, 0);
	lv_obj_set_style_pad_hor(card, 12, 0);
	lv_obj_set_style_pad_ver(card, 8, 0);
	ui_row(card, 12);
	text = ui_box(card);
	lv_obj_set_flex_grow(text, 1);
	ui_column(text, 0);
	row = sr.head = ui_box(text);
	ui_row(row, 8);
	sr.led = ui_led(row, LED_OFF);
	sr.title = ui_label(row, fonts.label, C_INK, 2, "");
	lv_obj_set_style_text_font(sr.title, fonts.mono14_bold, 0);
	sr.detail = ui_label(text, fonts.body14, C_MUTED, 0, "");
	lv_obj_set_width(sr.detail, LV_PCT(100));
	lv_label_set_long_mode(sr.detail, LV_LABEL_LONG_MODE_WRAP);

	sr.track = ui_box(card);
	lv_obj_set_size(sr.track, 52, 32);
	lv_obj_set_style_radius(sr.track, 16, 0);
	lv_obj_set_style_bg_opa(sr.track, LV_OPA_COVER, 0);
	lv_obj_set_ext_click_area(sr.track, 8);
	lv_obj_set_clickable(sr.track, true);
	lv_obj_add_event_cb(sr.track, toggled, LV_EVENT_CLICKED, NULL);
	sr.spin = ui_spinner(card, 24, 3);
	lv_obj_set_style_margin_hor(sr.spin, 14, 0);
	lv_obj_set_hidden(sr.spin, true);
	sr.knob = ui_box(sr.track);
	lv_obj_set_size(sr.knob, 26, 26);
	lv_obj_set_style_radius(sr.knob, 13, 0);
	lv_obj_set_style_bg_opa(sr.knob, LV_OPA_COVER, 0);

	warn = ui_box(content);
	lv_obj_set_width(warn, LV_PCT(100));
	ui_row(warn, 8);
	lv_obj_set_flex_align(warn, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
	icon_create(warn, ICON_WARN, 18, C_AMBER, 2);
	l = ui_label(warn, fonts.body15, C_AMBER, 0, tx(T_SERIAL_WARN));
	lv_obj_set_flex_grow(l, 1);
	lv_label_set_long_mode(l, LV_LABEL_LONG_MODE_WRAP);
	lv_obj_set_style_text_line_space(l, 1, 0);

	refresh();
	ui_register(SCR_SERIAL, scr);
}

void serial_update(const struct wifi_view *v)
{
	sr.v = *v;
	sr.have = true;
	refresh();
}
