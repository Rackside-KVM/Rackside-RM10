/* Access: the SSH, serial console and virtual media switches of the canvas board Access: three rows of 50 px
 * and no title. Each changes only
 * when the screen has a PIN (then nobody gets here without it); without one, the row shows the state and
 * says where to set one. SSH also needs a key, which only the web page can add. */
#include "icons.h"
#include "ui.h"

struct ui_access_ops ui_access_ops;

struct sw_row {
	lv_obj_t *head, *led, *title, *detail, *track, *knob, *spin;
};

static struct {
	struct sw_row ssh, serial, media;
	struct wifi_view v;
	bool have;
} ac;

static bool serial_can_change(void)
{
	return ac.have && ac.v.serial.known && !ac.v.serial.forced && !ac.v.serial.busy &&
	       ac.v.serial.root_password && settings_has_pin(ui_settings());
}

static bool media_row_can_change(void)
{
	return ac.have && media_can_change(ac.v.media.known, ac.v.media.busy, settings_has_pin(ui_settings()));
}

static bool ssh_can_change(void)
{
	return ac.have && ac.v.ssh.known && !ac.v.ssh.forced && !ac.v.ssh.busy &&
	       (ac.v.ssh.on || ac.v.ssh.has_keys) && settings_has_pin(ui_settings());
}

/* One row: LED and NAME · ON or OFF, a line under it, and the switch (a spinner while reading or changing,
 * canvas board Access). */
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

/* The line under the media row. */
static enum text media_detail(void)
{
	switch (media_line(ac.v.media.known, ac.v.media.busy, ac.v.media.failed, ac.v.media.on,
			   settings_has_pin(ui_settings()))) {
	case MEDIA_LINE_UNKNOWN:
		return T_SERIAL_UNKNOWN;
	case MEDIA_LINE_CHANGING:
		return T_SERIAL_CHANGING;
	case MEDIA_LINE_FAILED:
		return T_MEDIA_FAILED;
	case MEDIA_LINE_NO_PIN:
		return T_SERIAL_NO_PIN;
	case MEDIA_LINE_ON:
		return T_MEDIA_ON_HINT;
	case MEDIA_LINE_OFF:
		break;
	}
	return T_MEDIA_OFF_HINT;
}

static void refresh(void)
{
	const struct wifi_view *v = &ac.v;
	bool pin = settings_has_pin(ui_settings());
	bool ssh_known = ac.have && v->ssh.known, ser_known = ac.have && v->serial.known;
	bool med_known = ac.have && v->media.known;
	bool ssh_on = ssh_known && v->ssh.on, ser_on = ser_known && v->serial.on;
	bool med_on = med_known && v->media.on;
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

	show_row(&ac.media, med_known, v->media.busy, med_on, media_row_can_change(), T_MEDIA_ON, T_MEDIA_OFF,
		 media_detail());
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

static void media_toggled(lv_event_t *e)
{
	(void)e;
	if (!media_row_can_change() || !ui_access_ops.set_media)
		return;
	ui_access_ops.set_media(!ac.v.media.on);
	ac.v.media.busy = true;
	refresh();
}

/* The whole row is the target (50 px tall), not only the switch. */
static void build_row(lv_obj_t *parent, struct sw_row *r, lv_event_cb_t cb)
{
	lv_obj_t *card, *text;

	card = ui_card(parent);
	lv_obj_set_size(card, LV_PCT(100), 50);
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
	r->detail = ui_label(text, fonts.body13, C_MUTED, 0, "");
	lv_obj_set_width(r->detail, LV_PCT(100));
	lv_label_set_long_mode(r->detail, LV_LABEL_LONG_MODE_DOTS);

	r->track = ui_box(card);
	lv_obj_set_size(r->track, 48, 28);
	lv_obj_set_style_radius(r->track, 14, 0);
	lv_obj_set_style_bg_opa(r->track, LV_OPA_COVER, 0);
	r->spin = ui_spinner(card, 24, 3);
	lv_obj_set_style_margin_hor(r->spin, 14, 0);
	lv_obj_set_hidden(r->spin, true);
	r->knob = ui_box(r->track);
	lv_obj_set_size(r->knob, 22, 22);
	lv_obj_set_style_radius(r->knob, 11, 0);
	lv_obj_set_style_bg_opa(r->knob, LV_OPA_COVER, 0);
}

void access_build(void)
{
	lv_obj_t *scr, *content;

	content = ui_back_screen(&scr, SCR_PANEL);
	lv_obj_set_style_pad_ver(content, 9, 0);
	ui_column(content, 6);
	build_row(content, &ac.ssh, ssh_toggled);
	build_row(content, &ac.serial, serial_toggled);
	build_row(content, &ac.media, media_toggled);
	refresh();
	ui_register(SCR_ACCESS, scr);
}

void access_update(const struct wifi_view *v)
{
	ac.v = *v;
	ac.have = true;
	refresh();
}
