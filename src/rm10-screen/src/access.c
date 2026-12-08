/* Access: the SSH and serial console switches of the canvas board Serial (titled Access). Each changes only
 * when the screen has a PIN (then nobody gets here without it); without one, the row shows the state and
 * says where to set one. SSH also needs a key, which only the web page can add. */
#include "icons.h"
#include "ui.h"

struct ui_access_ops ui_access_ops;

struct sw_row {
	lv_obj_t *head, *led, *title, *detail, *track, *knob, *spin;
};

static struct {
	struct sw_row ssh, serial;
	struct wifi_view v;
	bool have;
} ac;

static bool serial_can_change(void)
{
	return ac.have && ac.v.serial.known && !ac.v.serial.forced && !ac.v.serial.busy &&
	       ac.v.serial.root_password && settings_has_pin(ui_settings());
}

static bool ssh_can_change(void)
{
	return ac.have && ac.v.ssh.known && !ac.v.ssh.forced && !ac.v.ssh.busy &&
	       (ac.v.ssh.on || ac.v.ssh.has_keys) && settings_has_pin(ui_settings());
}

/* One row: LED and NAME · ON or OFF, a line under it, and the switch (a spinner while reading or changing,
 * canvas board Serial). */
static void show_row(struct sw_row *r, bool known, bool busy, bool on, bool can, enum text on_text,
		     enum text off_text, enum text detail)
{
	bool waiting = !known || busy;

	lv_label_set_text(r->title, tx(on ? on_text : off_text));
	lv_label_set_text(r->detail, tx(detail));
	ui_led_set(r->led, on ? LED_GREEN : LED_OFF);
	lv_obj_set_style_bg_color(r->track, lv_color_hex(on ? C_AMBER : C_OFF), 0);
	lv_obj_set_style_bg_color(r->knob, lv_color_hex(on ? 0xFFFFFF : C_INK), 0);
	lv_obj_align(r->knob, on ? LV_ALIGN_RIGHT_MID : LV_ALIGN_LEFT_MID, on ? -3 : 3, 0);
	lv_obj_set_style_opa(r->track, can ? LV_OPA_COVER : LV_OPA_40, 0);
	lv_obj_set_hidden(r->head, !known);
	lv_obj_set_hidden(r->track, waiting);
	lv_obj_set_hidden(r->spin, !waiting);
}

static void refresh(void)
{
	const struct wifi_view *v = &ac.v;
	bool pin = settings_has_pin(ui_settings());
	bool ssh_known = ac.have && v->ssh.known, ser_known = ac.have && v->serial.known;
	bool ssh_on = ssh_known && v->ssh.on, ser_on = ser_known && v->serial.on;
	enum text d;

	if (!ac.ssh.title)
		return;
	if (!ssh_known)
		d = T_SERIAL_UNKNOWN;
	else if (v->ssh.busy)
		d = T_SERIAL_CHANGING;
	else if (v->ssh.forced)
		d = T_SERIAL_FORCED;
	else if (!v->ssh.on && !v->ssh.has_keys)
		d = T_SSH_NO_KEY;
	else if (!pin)
		d = T_SERIAL_NO_PIN;
	else
		d = ssh_on ? T_SSH_ON_HINT : T_SSH_OFF_HINT;
	show_row(&ac.ssh, ssh_known, v->ssh.busy, ssh_on, ssh_can_change(), T_SSH_ON, T_SSH_OFF, d);

	if (!ser_known)
		d = T_SERIAL_UNKNOWN;
	else if (v->serial.busy)
		d = T_SERIAL_CHANGING;
	else if (v->serial.forced)
		d = T_SERIAL_FORCED;
	else if (!v->serial.root_password)
		d = T_SERIAL_NO_ROOT;
	else if (!pin)
		d = T_SERIAL_NO_PIN;
	else
		d = ser_on ? T_SERIAL_ON_HINT : T_SERIAL_OFF_HINT;
	show_row(&ac.serial, ser_known, v->serial.busy, ser_on, serial_can_change(), T_SERIAL_ON, T_SERIAL_OFF, d);
	panel_access_led(ssh_on || ser_on);
}

static void ssh_toggled(lv_event_t *e)
{
	(void)e;
	if (!ssh_can_change() || !ui_access_ops.set_ssh)
		return;
	ui_access_ops.set_ssh(!ac.v.ssh.on);
	ac.v.ssh.busy = true;
	refresh();
}

static void serial_toggled(lv_event_t *e)
{
	(void)e;
	if (!serial_can_change() || !ui_access_ops.set_serial)
		return;
	ui_access_ops.set_serial(!ac.v.serial.on);
	ac.v.serial.busy = true;
	refresh();
}

/* The whole row is the target (62 px tall), not only the switch. */
static void build_row(lv_obj_t *parent, struct sw_row *r, lv_event_cb_t cb)
{
	lv_obj_t *card, *text;

	card = ui_card(parent);
	lv_obj_set_size(card, LV_PCT(100), 62);
	lv_obj_set_style_radius(card, 10, 0);
	lv_obj_set_style_pad_hor(card, 12, 0);
	lv_obj_set_style_pad_ver(card, 0, 0);
	ui_row(card, 12);
	lv_obj_set_clickable(card, true);
	lv_obj_add_event_cb(card, cb, LV_EVENT_CLICKED, NULL);
	text = ui_box(card);
	lv_obj_set_flex_grow(text, 1);
	ui_column(text, 3);
	r->head = ui_box(text);
	ui_row(r->head, 8);
	r->led = ui_led(r->head, LED_OFF);
	r->title = ui_label(r->head, fonts.label, C_INK, 2, "");
	lv_obj_set_style_text_font(r->title, fonts.mono14_bold, 0);
	r->detail = ui_label(text, fonts.body14, C_MUTED, 0, "");
	lv_obj_set_width(r->detail, LV_PCT(100));
	lv_label_set_long_mode(r->detail, LV_LABEL_LONG_MODE_DOTS);

	r->track = ui_box(card);
	lv_obj_set_size(r->track, 52, 32);
	lv_obj_set_style_radius(r->track, 16, 0);
	lv_obj_set_style_bg_opa(r->track, LV_OPA_COVER, 0);
	r->spin = ui_spinner(card, 24, 3);
	lv_obj_set_style_margin_hor(r->spin, 14, 0);
	lv_obj_set_hidden(r->spin, true);
	r->knob = ui_box(r->track);
	lv_obj_set_size(r->knob, 26, 26);
	lv_obj_set_style_radius(r->knob, 13, 0);
	lv_obj_set_style_bg_opa(r->knob, LV_OPA_COVER, 0);
}

void access_build(void)
{
	lv_obj_t *scr, *content;

	content = ui_back_screen(&scr, SCR_PANEL);
	lv_obj_set_style_pad_ver(content, 9, 0);
	ui_column(content, 6);
	ui_label(content, fonts.title, C_INK, 0, tx(T_ACCESS_TITLE));
	build_row(content, &ac.ssh, ssh_toggled);
	build_row(content, &ac.serial, serial_toggled);
	refresh();
	ui_register(SCR_ACCESS, scr);
}

void access_update(const struct wifi_view *v)
{
	ac.v = *v;
	ac.have = true;
	refresh();
}
