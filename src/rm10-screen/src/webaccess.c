/* Web access, as the canvas board WebAccess draws it: the reset of the web password, the 2FA key and the
 * sessions. The button is held 2 s (as Install on the update screen is); rm10-web-reset.service does the
 * work as root and writes its progress to a file, which main reads every second (webreset.c). The state
 * machine is in logic.c (web_reset_*): this file draws it. */
#include <stdio.h>

#include "ui.h"

#define TICK_MS 40

struct ui_web_reset_ops ui_web_reset_ops;

static struct {
	lv_obj_t *address, *led, *head, *note, *button, *fill, *label, *label_dark, *busy, *ok;
	lv_timer_t *timer;
	struct web_reset w;
	bool no_password;
	uint32_t pressed_at;
	int pct;
} wa;

static void refresh(void)
{
	enum web_reset_state s = wa.w.state;
	enum led led = LED_GREEN;
	enum text head = wa.no_password ? T_WA_NO_PASSWORD : T_WA_PASSWORD_SET, note = T_WA_IDLE_NOTE;
	bool hold = s == WR_IDLE || s == WR_HOLDING;
	int pct = s == WR_HOLDING ? wa.pct : 0;

	if (!wa.head)
		return;
	switch (s) {
	case WR_IDLE:
		/* The web has no password to show as set, before the first setup. Whether 2FA is on, the screen cannot
		 * know: the key is kvmd's, and nothing it may read says so. */
		led = wa.no_password ? LED_OFF : LED_GREEN;
		break;
	case WR_HOLDING:
		led = LED_AMBER;
		head = T_WA_KEEP_HOLDING;
		note = T_WA_HOLDING_NOTE;
		break;
	case WR_WORKING:
		led = LED_AMBER;
		head = T_WA_RESETTING;
		note = T_WA_RESETTING_NOTE;
		break;
	case WR_DONE:
		head = T_WA_DONE;
		note = T_WA_DONE_NOTE;
		break;
	case WR_UNCHANGED:
		led = LED_RED;
		head = T_WA_UNCHANGED;
		note = T_WA_UNCHANGED_NOTE;
		break;
	case WR_PARTIAL:
		led = LED_RED;
		head = T_WA_PARTIAL;
		note = T_WA_PARTIAL_NOTE;
		break;
	case WR_FAILED:
		led = LED_RED;
		head = T_WA_FAILED;
		note = T_WA_FAILED_NOTE;
		break;
	}
	ui_led_set(wa.led, led);
	/* Off here is a lighter grey than the other screens' off LEDs, as the board draws it. */
	if (led == LED_OFF)
		lv_obj_set_style_bg_color(wa.led, lv_color_hex(0x5A554E), 0);
	lv_label_set_text(wa.head, tx(head));
	lv_label_set_text(wa.note, tx(note));
	lv_obj_set_style_text_color(wa.note, lv_color_hex(s >= WR_UNCHANGED ? C_RED : C_MUTED), 0);
	lv_label_set_text(wa.label, tx(s == WR_HOLDING ? T_WA_KEEP_HOLDING : T_WA_HOLD));
	lv_label_set_text(wa.label_dark, tx(s == WR_HOLDING ? T_WA_KEEP_HOLDING : T_WA_HOLD));
	/* The fill runs from the left and clips its own copy of the label, dark, at the same place as the amber one
	 * under it: no letter is ever amber on amber. */
	lv_obj_set_width(wa.fill, LV_PCT(pct));
	lv_obj_set_hidden(wa.button, !hold);
	lv_obj_set_hidden(wa.busy, s != WR_WORKING);
	lv_obj_set_hidden(wa.ok, s < WR_DONE);
}

static void tick(lv_timer_t *t)
{
	uint32_t held = lv_tick_elaps(wa.pressed_at);
	double before;
	bool launched;

	if (wa.w.state != WR_HOLDING) {
		lv_timer_pause(t);
		return;
	}
	wa.pct = web_reset_hold_pct(held);
	if (web_reset_hold_done(held)) {
		lv_timer_pause(t);
		/* The second is read before the command runs: root's records of this run say they started at or after it. */
		before = boot_seconds();
		launched = ui_web_reset_ops.start && ui_web_reset_ops.start();
		web_reset_launch(&wa.w, before, launched);
	}
	refresh();
}

static void pressed(lv_event_t *e)
{
	lv_event_code_t code = lv_event_get_code(e);

	if (code == LV_EVENT_PRESSED) {
		web_reset_press(&wa.w);
		if (wa.w.state != WR_HOLDING)
			return;
		wa.pressed_at = lv_tick_get();
		wa.pct = 0;
		lv_timer_resume(wa.timer);
		refresh();
	} else if (code == LV_EVENT_RELEASED || code == LV_EVENT_PRESS_LOST) {
		web_reset_release(&wa.w);
		lv_timer_pause(wa.timer);
		wa.pct = 0;
		refresh();
	}
}

/* A hold does not outlive its screen (another one came in front, or the screens were built again), and a result that
 * was shown is not kept for the next visit. */
static void leave(void)
{
	web_reset_release(&wa.w);
	if (wa.timer)
		lv_timer_pause(wa.timer);
	wa.pct = 0;
	web_reset_ack(&wa.w);
}

static void unloading(lv_event_t *e)
{
	leave();
	refresh();
}

static void acknowledged(lv_event_t *e)
{
	web_reset_ack(&wa.w);
	refresh();
}

void web_access_build(void)
{
	lv_obj_t *scr, *content, *title_row, *row;

	content = ui_back_screen(&scr, SCR_DEVICE);
	lv_obj_set_style_pad_ver(content, 9, 0);
	lv_obj_add_event_cb(scr, unloading, LV_EVENT_SCREEN_UNLOAD_START, NULL);
	/* Built again with a hold in progress (a language change, the PIN removed): the object it was held on is gone. */
	if (wa.w.state == WR_HOLDING) {
		web_reset_release(&wa.w);
		wa.pct = 0;
		if (wa.timer)
			lv_timer_pause(wa.timer);
	}

	title_row = ui_box(content);
	lv_obj_set_width(title_row, LV_PCT(100));
	ui_row(title_row, 10);
	lv_obj_set_flex_align(title_row, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_END);
	ui_label(title_row, fonts.title, C_INK, 0, tx(T_WA_TITLE));
	wa.address = ui_label(title_row, fonts.mono13, C_MUTED, 0, "");
	lv_obj_set_flex_grow(wa.address, 1);
	lv_obj_set_style_text_align(wa.address, LV_TEXT_ALIGN_RIGHT, 0);
	lv_label_set_long_mode(wa.address, LV_LABEL_LONG_MODE_DOTS);
	lv_obj_set_height(wa.address, lv_font_get_line_height(fonts.mono13));

	row = ui_box(content);
	ui_row(row, 8);
	wa.led = ui_led(row, LED_OFF);
	wa.head = ui_label(row, fonts.mono14_bold, C_INK, 2, "");

	wa.note = ui_label(content, fonts.body15, C_MUTED, 0, "");
	lv_obj_set_width(wa.note, LV_PCT(100));
	lv_obj_set_flex_grow(wa.note, 1);
	lv_label_set_long_mode(wa.note, LV_LABEL_LONG_MODE_WRAP);
	lv_obj_set_style_text_line_space(wa.note, 1, 0);

	/* Hold: a dark amber button, the amber fill growing over it. */
	wa.button = ui_box(content);
	lv_obj_set_size(wa.button, LV_PCT(100), 44);
	lv_obj_set_style_radius(wa.button, 8, 0);
	lv_obj_set_style_clip_corner(wa.button, true, 0);
	lv_obj_set_style_bg_color(wa.button, lv_color_hex(0x3A2A10), 0);
	lv_obj_set_style_bg_opa(wa.button, LV_OPA_COVER, 0);
	lv_obj_set_clickable(wa.button, true);
	lv_obj_set_ext_click_area(wa.button, 6);
	ui_row(wa.button, 0);
	lv_obj_set_flex_align(wa.button, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	wa.label = ui_label(wa.button, fonts.label, C_AMBER, 1, "");
	wa.fill = ui_box(wa.button);
	lv_obj_set_ignore_layout(wa.fill, true);
	lv_obj_set_size(wa.fill, 0, LV_PCT(100));
	lv_obj_set_style_bg_color(wa.fill, lv_color_hex(C_AMBER), 0);
	lv_obj_set_style_bg_opa(wa.fill, LV_OPA_COVER, 0);
	lv_obj_align(wa.fill, LV_ALIGN_LEFT_MID, 0, 0);
	/* Both labels are as wide as the button, centred and aligned the same way, so the dark copy in the fill (which
	 * clips it) lies exactly over the amber one, at the same pixels. */
	lv_obj_update_layout(wa.button);
	lv_obj_set_ignore_layout(wa.label, true);
	lv_obj_set_width(wa.label, lv_obj_get_width(wa.button));
	lv_obj_set_style_text_align(wa.label, LV_TEXT_ALIGN_CENTER, 0);
	lv_obj_align(wa.label, LV_ALIGN_LEFT_MID, 0, 0);
	wa.label_dark = ui_label(wa.fill, fonts.label, C_ON_AMBER, 1, "");
	lv_obj_set_width(wa.label_dark, lv_obj_get_width(wa.button));
	lv_obj_set_style_text_align(wa.label_dark, LV_TEXT_ALIGN_CENTER, 0);
	lv_obj_align(wa.label_dark, LV_ALIGN_LEFT_MID, 0, 0);
	lv_obj_add_event_cb(wa.button, pressed, LV_EVENT_ALL, NULL);

	wa.busy = ui_box(content);
	lv_obj_set_size(wa.busy, LV_PCT(100), 44);
	ui_row(wa.busy, 12);
	ui_spinner(wa.busy, 24, 3);
	ui_label(wa.busy, fonts.body14, C_MUTED, 0, tx(T_WA_WAIT));

	wa.ok = ui_box(content);
	lv_obj_set_size(wa.ok, LV_PCT(100), 44);
	lv_obj_set_style_radius(wa.ok, 8, 0);
	lv_obj_set_style_bg_color(wa.ok, lv_color_hex(C_SELECTED), 0);
	lv_obj_set_style_bg_opa(wa.ok, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(wa.ok, lv_color_hex(C_OFF), 0);
	lv_obj_set_style_border_width(wa.ok, 1, 0);
	lv_obj_set_layout(wa.ok, LV_LAYOUT_FLEX);
	lv_obj_set_flex_align(wa.ok, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	ui_pressable(wa.ok);
	ui_label(wa.ok, fonts.label, C_INK, 1, tx(T_WA_OK));
	lv_obj_set_clickable(wa.ok, true);
	lv_obj_add_event_cb(wa.ok, acknowledged, LV_EVENT_CLICKED, NULL);

	/* One timer for the life of the app: the screens are built again when the language changes. */
	if (!wa.timer) {
		wa.timer = lv_timer_create(tick, TICK_MS, NULL);
		lv_timer_pause(wa.timer);
	}
	refresh();
	ui_register(SCR_WEB_ACCESS, scr);
}

void web_access_address(const char *address)
{
	char buf[96];

	if (!wa.address)
		return;
	if (address[0])
		snprintf(buf, sizeof(buf), "https://%s", address);
	else
		snprintf(buf, sizeof(buf), "%s", tx(T_NO_NETWORK_LOWER));
	lv_label_set_text(wa.address, buf);
}

void web_access_status(const struct web_reset_view *v)
{
	enum web_reset_state before = wa.w.state;
	bool had = wa.no_password;

	wa.no_password = v->no_password;
	web_reset_poll(&wa.w, v, boot_seconds());
	if (before != wa.w.state || had != wa.no_password)
		refresh();
}

bool web_access_holding(void)
{
	return wa.w.state == WR_HOLDING;
}

bool web_access_busy(void)
{
	return web_reset_busy(&wa.w, boot_seconds());
}

void web_access_sim(enum web_reset_state state, int pct, bool no_password)
{
	wa.w.state = state;
	wa.pct = pct;
	wa.no_password = no_password;
	refresh();
}
