/* Button recovery, as the canvas board ButtonRecovery draws it: an owner with no way in pressed the reset button 3
 * times, the root daemon reset the web access and opened a window, and a browser on /setup/ asks for two numbers
 * that the owner confirms by pressing the button that many times. The daemon's view comes from its file
 * (btnread.c, once a second); logic.c (button_recovery_*) says which of the board's states it is.
 * The screen never shows the numbers to press: they belong to one browser, and a stranger who asked first could
 * otherwise have the owner press for them. It shows no secret, so it comes in front of the PIN pad too. */
#include <stdio.h>
#include <string.h>

#include "ui.h"

static struct {
	lv_obj_t *left, *title, *text, *led, *asking, *presses;
} br;
static struct button_recovery_view view;           /* the last file read */
static struct button_recovery_view dismissed_view;
static bool dismissed;                             /* Back: hidden until the phase or the last result changes */
static char address[96];                           /* what the browser is told to open ("" without a network) */
static double resetting_since;                     /* boot second resetting was first seen, 0 when it is not */

/* Screens that show before anyone could read anything, or that nothing may cover (the factory reset's countdown). */
static bool covered(enum screen_id cur)
{
	return cur == SCR_BOOTING || cur == SCR_ERROR || cur == SCR_RESET;
}

static bool window_open(void)
{
	return button_recovery_state(&view, boot_seconds()) != BR_HIDDEN;
}

bool btnrec_active(void)
{
	return window_open();
}

bool btnrec_shown(void)
{
	return window_open() && !dismissed;
}

/* What each state says: title, text, ink of the title, LED. The text of Open names the address. */
static void say(enum br_state s)
{
	static const struct {
		enum text title, text;
		uint32_t ink;
		enum led led;
	} says[] = {
		[BR_RESETTING] = { T_BR_RESETTING, T_BR_RESETTING_TEXT, C_INK, LED_AMBER },
		[BR_OPEN] = { T_BR_OPEN, T_BR_OPEN_TEXT, C_INK, LED_OFF },
		[BR_ASKING] = { T_BR_ASKING_TITLE, T_BR_ASKING_TEXT, C_INK, LED_AMBER },
		[BR_PRESSING] = { T_BR_PRESSING, T_BR_PRESSING_TEXT, C_INK, LED_AMBER },
		[BR_TWO] = { T_BR_TWO, T_BR_TWO_TEXT, C_RED, LED_RED },
		[BR_COUNT] = { T_BR_COUNT_TITLE, T_BR_COUNT_TEXT, C_RED, LED_RED },
		[BR_CONFIRMED] = { T_BR_CONFIRMED, T_BR_CONFIRMED_TEXT, C_GREEN, LED_GREEN },
	};
	char buf[256], num[16];
	bool counting = s != BR_RESETTING;

	lv_label_set_text(br.title, tx(says[s].title));
	lv_obj_set_style_text_color(br.title, lv_color_hex(says[s].ink), 0);
	if (s == BR_OPEN && !address[0])
		snprintf(buf, sizeof(buf), "%s", tx(T_BR_NO_NETWORK_TEXT));
	else if (s == BR_OPEN)
		snprintf(buf, sizeof(buf), tx(says[s].text), address);
	else
		snprintf(buf, sizeof(buf), "%s", tx(says[s].text));
	lv_label_set_text(br.text, buf);
	ui_led_set(br.led, says[s].led);
	snprintf(num, sizeof(num), "%d", view.asking);
	lv_label_set_text(br.asking, counting ? num : "–");
	snprintf(num, sizeof(num), "%d", view.presses);
	lv_label_set_text(br.presses, counting && view.presses > 0 ? num : "–");
}

static void refresh(void)
{
	enum br_state s = button_recovery_state(&view, boot_seconds());
	char buf[32];
	int left = button_recovery_left(&view, boot_seconds());

	if (!br.title || s == BR_HIDDEN)
		return;
	say(s);
	/* Resetting has no end yet: no countdown. */
	snprintf(buf, sizeof(buf), tx(T_BR_LEFT), left / 60, left % 60);
	lv_label_set_text(br.left, view.has_until ? buf : "");
}

void btnrec_update(const struct button_recovery_view *v)
{
	enum screen_id cur = ui_current();

	double now = boot_seconds();

	view = *v;
	/* How long resetting has been in front: a daemon that died in it is given up on (logic.c). */
	if (view.phase != BRP_RESETTING)
		resetting_since = 0;
	else if (resetting_since == 0)
		resetting_since = now;
	view.resetting_since = resetting_since;
	/* What fell to 0 while hidden may come up again, and then brings the screen back. */
	if (dismissed && view.asking == 0)
		dismissed_view.asking = 0;
	if (dismissed && view.presses == 0)
		dismissed_view.presses = 0;
	if (!window_open() || (dismissed && !button_recovery_same_event(&dismissed_view, &view)))
		dismissed = false;
	refresh();
	if (btnrec_shown() && cur != SCR_BUTTON_RECOVERY && !covered(cur))
		ui_show(SCR_BUTTON_RECOVERY);
	else if (!btnrec_shown() && cur == SCR_BUTTON_RECOVERY)
		ui_show(ui_home());     /* the window ended or the password was set: where it would be */
}

void btnrec_address(const char *addr)
{
	char before[sizeof(address)];

	snprintf(before, sizeof(before), "%s", address);
	if (addr[0])
		snprintf(address, sizeof(address), "https://%s", addr);
	else
		address[0] = '\0';
	if (strcmp(before, address))
		refresh();
}

/* A tap is the Back: this screen has no other control, and the person's hand is on the button. It comes
 * back by itself at the next phase or result, and when a browser asks or the presses start. */
static void tapped(lv_event_t *e)
{
	dismissed = true;
	dismissed_view = view;
	ui_show(ui_home());
}

void btnrec_build(void)
{
	lv_obj_t *scr = ui_screen(), *top, *tag, *counters;
	struct {
		lv_obj_t **value;
		enum text label;
		bool led;
	} cards[] = { { &br.asking, T_BR_ASKING, true }, { &br.presses, T_BR_PRESSES, false } };
	size_t i;

	lv_obj_set_style_pad_ver(scr, 12, 0);
	lv_obj_set_style_pad_hor(scr, 16, 0);
	ui_column(scr, 6);
	lv_obj_set_clickable(scr, true);
	lv_obj_add_event_cb(scr, tapped, LV_EVENT_CLICKED, NULL);

	top = ui_box(scr);
	lv_obj_set_width(top, LV_PCT(100));
	ui_row(top, 10);
	lv_obj_set_flex_align(top, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	tag = ui_label(top, fonts.label, C_ON_AMBER, 2, tx(T_BR_TAG));
	lv_obj_set_style_bg_color(tag, lv_color_hex(C_AMBER), 0);
	lv_obj_set_style_bg_opa(tag, LV_OPA_COVER, 0);
	lv_obj_set_style_radius(tag, 3, 0);
	lv_obj_set_style_pad_ver(tag, 2, 0);
	lv_obj_set_style_pad_hor(tag, 8, 0);
	br.left = ui_label(top, fonts.mono14, C_MUTED, 0, "");

	br.title = ui_label(scr, fonts.title, C_INK, 0, "");
	br.text = ui_label(scr, fonts.body15, C_MUTED, 0, "");
	lv_obj_set_width(br.text, LV_PCT(100));
	lv_obj_set_flex_grow(br.text, 1);
	lv_label_set_long_mode(br.text, LV_LABEL_LONG_MODE_WRAP);

	/* Two cards of the same width: the claims asking (with the LED) and the presses counted. */
	counters = ui_box(scr);
	lv_obj_set_width(counters, LV_PCT(100));
	ui_row(counters, 8);
	for (i = 0; i < sizeof(cards) / sizeof(cards[0]); i++) {
		lv_obj_t *card = ui_card(counters), *right;

		lv_obj_set_size(card, 208, LV_SIZE_CONTENT);
		lv_obj_set_style_radius(card, 8, 0);
		lv_obj_set_style_pad_ver(card, 6, 0);
		lv_obj_set_style_pad_hor(card, 12, 0);
		ui_row(card, 0);
		lv_obj_set_flex_align(card, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
		ui_label(card, fonts.label, C_MUTED, 2, tx(cards[i].label));
		right = ui_box(card);
		ui_row(right, 8);
		if (cards[i].led)
			br.led = ui_led(right, LED_OFF);
		*cards[i].value = ui_label(right, fonts.mono18_bold, C_INK, 0, "–");
	}
	ui_register(SCR_BUTTON_RECOVERY, scr);
	refresh();
}

void btnrec_sim(const struct button_recovery_view *v, bool hidden_by_back)
{
	view = *v;
	dismissed = hidden_by_back;
	refresh();
}
