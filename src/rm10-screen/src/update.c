/* Software update: the canvas board Update (lever State). The same engine as the web's System › Updates,
 * through the extras' screen routes. Install is held 2 s, as the restart is: one hold downloads, checks
 * the signature, installs into the other slot and restarts. An image that is not signed stops before
 * installing and needs a second hold. Cancel, in Install's place during the download, is held 2 s too.
 * The token for private releases is set on the web, never here. */
#include <stdio.h>
#include <string.h>
#include <time.h>

#include "icons.h"
#include "ui.h"

#define HOLD_MS 2000
#define OWN_WAIT 60             /* seconds: root copies the image before it shows the code */

struct ui_update_ops ui_update_ops;

static struct {
	lv_obj_t *led, *head, *detail, *spin, *button, *fill, *label, *bar, *bar_fill, *warn, *note;
	struct update_view u;
	enum update_status shown;
	bool held;
} up;

static long mb(long bytes)
{
	return (bytes + 512 * 1024) / (1024 * 1024);
}

/* "0.2.0 · checked 14:02" today, "0.2.0 · checked 07 DEC" before. */
static void checked_line(char *buf, size_t len)
{
	time_t now = time(NULL);
	struct tm when, today;
	char at[24];

	if (!up.u.checked_at) {
		snprintf(buf, len, tx(T_UP_NOT_CHECKED), up.u.current);
		return;
	}
	localtime_r(&up.u.checked_at, &when);
	localtime_r(&now, &today);
	if (when.tm_year == today.tm_year && when.tm_yday == today.tm_yday) {
		format_time(at, sizeof(at), &when);
		snprintf(buf, len, tx(T_UP_CHECKED), up.u.current, at);
	} else {
		format_date(at, sizeof(at), &when, i18n_get());
		snprintf(buf, len, tx(T_UP_CHECKED_DAY), up.u.current, at + 4);  /* without the week day */
	}
}

static void button_style(bool primary, enum text label)
{
	lv_obj_set_style_bg_color(up.button, lv_color_hex(primary ? C_AMBER : C_SELECTED), 0);
	lv_obj_set_style_border_width(up.button, primary ? 0 : 1, 0);
	lv_obj_set_style_text_color(up.label, lv_color_hex(primary ? C_ON_AMBER : C_INK), 0);
	lv_obj_set_style_bg_color(up.fill, lv_color_hex(primary ? C_ON_AMBER : C_AMBER), 0);
	lv_label_set_text(up.label, tx(label));
}

/* The note under "Up to date": the last new version did not start, and which service it was, else the usual. */
static void trial_note(char *out, size_t size)
{
	char unit[64];
	char *dot;

	snprintf(unit, sizeof(unit), "%s", up.u.trial_failed);
	dot = strstr(unit, ".service");
	if (dot && !dot[8])
		*dot = '\0';  /* "rm10-extras", not "rm10-extras.service": a long word must not wrap in the middle */
	if (unit[0])
		snprintf(out, size, tx(T_UP_TRIAL_FAILED), unit);
	else
		snprintf(out, size, "%s", tx(T_UP_DAILY));
}

static void refresh(void)
{
	enum update_status s = update_status(&up.u);
	char head[48] = "", detail[96] = "", note[192] = "";
	enum led led = LED_OFF;
	bool busy = false, button = false, primary = false, bar = false, warn = false;
	enum text label = T_UP_CHECK;

	if (!up.head)
		return;
	up.shown = s;
	switch (s) {
	case UPS_UNKNOWN:
		busy = true;
		snprintf(head, sizeof(head), "%s", tx(T_UP_CHECKING));
		snprintf(detail, sizeof(detail), "%s", tx(T_UP_READING));
		snprintf(note, sizeof(note), "%s", tx(T_UP_DAILY));
		break;
	case UPS_CURRENT:
		led = LED_GREEN;
		snprintf(head, sizeof(head), "%s", tx(T_UP_TO_DATE));
		checked_line(detail, sizeof(detail));
		trial_note(note, sizeof(note));
		button = true;
		break;
	case UPS_CHECKING:
		busy = true;
		snprintf(head, sizeof(head), "%s", tx(T_UP_CHECKING));
		snprintf(detail, sizeof(detail), "github.com");
		snprintf(note, sizeof(note), "%s", tx(T_UP_DAILY));
		break;
	case UPS_AVAILABLE:
		led = LED_AMBER;
		snprintf(head, sizeof(head), tx(T_UP_AVAILABLE), up.u.available);
		snprintf(detail, sizeof(detail), tx(up.u.avail_signed ? T_UP_SIGNED_SIZE : T_UP_UNSIGNED_SIZE),
			 mb(up.u.avail_size), up.u.current);
		snprintf(note, sizeof(note), tx(T_UP_HOLD_NOTE), up.u.available, up.u.current);
		button = primary = true;
		label = T_UP_INSTALL;
		break;
	case UPS_NO_IMAGE:
		led = LED_AMBER;
		snprintf(head, sizeof(head), tx(T_UP_AVAILABLE), up.u.available);
		snprintf(detail, sizeof(detail), "%s", tx(T_UP_NO_IMAGE));
		snprintf(note, sizeof(note), "%s", tx(T_UP_NO_IMAGE_NOTE));
		button = true;
		break;
	case UPS_DOWNLOADING:
		led = LED_AMBER;
		snprintf(head, sizeof(head), "%s", tx(T_UP_DOWNLOADING));
		snprintf(detail, sizeof(detail), tx(T_UP_PROGRESS), up.u.pct, mb(up.u.avail_size) * up.u.pct / 100,
			 mb(up.u.avail_size));
		snprintf(note, sizeof(note), "%s", tx(T_UP_KVM_WORKS));
		button = bar = true;
		label = T_UP_CANCEL;
		break;
	case UPS_VERIFYING:
		led = LED_AMBER;
		busy = true;
		snprintf(head, sizeof(head), "%s", tx(T_UP_VERIFYING));
		snprintf(detail, sizeof(detail), "%s", tx(T_UP_SIG_SHA));
		snprintf(note, sizeof(note), "%s", tx(T_UP_THEN_RESTART));
		break;
	case UPS_UNSIGNED:
		led = LED_AMBER;
		snprintf(head, sizeof(head), "%s", tx(T_UP_NOT_SIGNED));
		snprintf(detail, sizeof(detail), tx(T_UP_NOT_PROJECT_KEY), up.u.job_version);
		snprintf(note, sizeof(note), "%s", tx(T_UP_TRUST));
		button = warn = true;
		label = T_UP_INSTALL;
		break;
	case UPS_INSTALLED:
		led = LED_GREEN;
		snprintf(head, sizeof(head), "%s", tx(T_UP_INSTALLED));
		snprintf(detail, sizeof(detail), tx(T_UP_NEXT_START), up.u.job_version);
		snprintf(note, sizeof(note), "%s", tx(T_UP_DAILY));
		break;
	case UPS_RESTARTING:
		led = LED_AMBER;
		busy = true;
		snprintf(head, sizeof(head), "%s", tx(T_UP_RESTARTING));
		snprintf(detail, sizeof(detail), tx(T_UP_INTO), up.u.job_version);
		snprintf(note, sizeof(note), "%s", tx(T_UP_COME_BACK));
		break;
	case UPS_CHECK_FAILED:
		led = LED_RED;
		snprintf(head, sizeof(head), "%s", tx(T_UP_CHECK_FAILED));
		snprintf(detail, sizeof(detail), "%s", tx(T_UP_NO_ANSWER));
		snprintf(note, sizeof(note), "%s", tx(T_UP_RETRY_HOUR));
		button = true;
		label = T_UP_RETRY;
		break;
	case UPS_TOKEN:
		led = LED_RED;
		snprintf(head, sizeof(head), "%s", tx(T_UP_NEEDS_TOKEN));
		snprintf(detail, sizeof(detail), "%s", tx(T_UP_PRIVATE));
		snprintf(note, sizeof(note), "%s", tx(T_UP_TOKEN_WEB));
		button = true;
		label = T_UP_RETRY;
		break;
	case UPS_FAILED:
		led = LED_RED;
		snprintf(head, sizeof(head), "%s", tx(T_UP_FAILED));
		snprintf(detail, sizeof(detail), tx(T_UP_STAYS), up.u.current);
		snprintf(note, sizeof(note), "%s", tx(T_UP_FAILED_NOTE));
		button = true;
		label = T_UP_RETRY;
		break;
	}
	/* An action on its way: the spinner holds the button's place until the answer. */
	if (up.u.asked) {
		busy = true;
		button = false;
	}
	ui_led_set(up.led, led);
	lv_label_set_text(up.head, head);
	lv_label_set_text(up.detail, detail);
	lv_label_set_text(up.note, note);
	lv_obj_set_style_text_color(up.note, lv_color_hex(warn ? C_AMBER : C_MUTED), 0);
	lv_obj_set_hidden(up.warn, !warn);
	lv_obj_set_hidden(up.spin, !busy);
	lv_obj_set_hidden(up.button, !button || busy);
	lv_obj_set_hidden(up.bar, !bar);
	lv_obj_set_width(up.bar_fill, LV_PCT(up.u.pct < 0 ? 0 : up.u.pct > 100 ? 100 : up.u.pct));
	button_style(primary, label);
}

/* Install (available or not signed) and Cancel are held; the others act on a tap. Cancel takes the place
 * Install had: held, a finger still on it or a second touch does not stop the download. */
static bool needs_hold(void)
{
	return up.shown == UPS_AVAILABLE || up.shown == UPS_UNSIGNED || up.shown == UPS_DOWNLOADING;
}

static void fill_width(void *obj, int32_t v)
{
	lv_obj_set_width(obj, v);
}

bool update_holding(void)
{
	return up.fill && lv_anim_get(up.fill, fill_width) != NULL;
}

static void held(lv_anim_t *a)
{
	up.held = true;
	lv_obj_set_width(up.fill, 0);
	if (up.shown == UPS_DOWNLOADING) {
		if (ui_update_ops.cancel)
			ui_update_ops.cancel();
	} else if (up.shown == UPS_AVAILABLE || up.shown == UPS_UNSIGNED) {
		/* The install of an image that is not signed makes root show a code for it: it is this screen's own, and
		 * is not shown as a web request (the id comes with the job, a moment later). */
		if (up.shown == UPS_UNSIGNED)
			web_own_expect(boot_seconds() + OWN_WAIT);
		if (ui_update_ops.apply)
			ui_update_ops.apply(up.shown == UPS_UNSIGNED);
	} else {
		return;  /* The step changed under the finger (the download ended): nothing to do. */
	}
	up.u.asked = true;
	refresh();
}

static void pressed(lv_event_t *e)
{
	lv_event_code_t code = lv_event_get_code(e);

	if (code == LV_EVENT_PRESSED)
		up.held = false;
	if (needs_hold()) {
		if (code == LV_EVENT_PRESSED) {
			lv_anim_t a;

			up.held = false;
			lv_anim_init(&a);
			lv_anim_set_var(&a, up.fill);
			lv_anim_set_exec_cb(&a, fill_width);
			lv_anim_set_values(&a, 0, lv_obj_get_width(up.button));
			lv_anim_set_duration(&a, HOLD_MS);
			lv_anim_set_completed_cb(&a, held);
			lv_anim_start(&a);
		} else if (code == LV_EVENT_RELEASED || code == LV_EVENT_PRESS_LOST) {
			lv_anim_delete(up.fill, fill_width);
			lv_obj_set_width(up.fill, 0);
		}
		return;
	}
	if (code != LV_EVENT_CLICKED)
		return;
	/* The finger that held Install is still down when the button turns into Cancel: its release is not
	 * a tap on Cancel. */
	if (up.held)
		return;
	if (ui_update_ops.check)
		ui_update_ops.check();
	up.u.asked = true;
	refresh();
}

void update_build(void)
{
	lv_obj_t *scr, *content, *card, *text, *row, *bottom;

	content = ui_back_screen(&scr, SCR_DEVICE);
	lv_obj_set_style_pad_ver(content, 9, 0);
	ui_column(content, 7);
	ui_label(content, fonts.title, C_INK, 0, tx(T_UPDATE_TITLE));

	card = ui_card(content);
	lv_obj_set_width(card, LV_PCT(100));
	lv_obj_set_style_radius(card, 10, 0);
	lv_obj_set_style_pad_hor(card, 12, 0);
	lv_obj_set_style_pad_ver(card, 8, 0);
	ui_row(card, 12);
	text = ui_box(card);
	lv_obj_set_flex_grow(text, 1);
	ui_column(text, 0);
	row = ui_box(text);
	ui_row(row, 8);
	up.led = ui_led(row, LED_OFF);
	up.head = ui_label(row, fonts.label, C_INK, 2, "");
	lv_obj_set_style_text_font(up.head, fonts.mono14_bold, 0);
	/* One line: a dots label only cuts with a fixed height. */
	up.detail = ui_label(text, fonts.body14, C_MUTED, 0, "");
	lv_obj_set_size(up.detail, LV_PCT(100), lv_font_get_line_height(fonts.body14));
	lv_label_set_long_mode(up.detail, LV_LABEL_LONG_MODE_DOTS);

	up.spin = ui_spinner(card, 24, 3);
	lv_obj_set_style_margin_hor(up.spin, 14, 0);
	up.button = ui_box(card);
	lv_obj_set_height(up.button, 44);
	lv_obj_set_style_pad_hor(up.button, 14, 0);
	lv_obj_set_style_radius(up.button, 8, 0);
	lv_obj_set_style_clip_corner(up.button, true, 0);
	lv_obj_set_style_bg_opa(up.button, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(up.button, lv_color_hex(C_OFF), 0);
	lv_obj_set_clickable(up.button, true);
	lv_obj_set_ext_click_area(up.button, 6);
	ui_row(up.button, 0);
	lv_obj_set_flex_align(up.button, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	up.fill = ui_box(up.button);
	lv_obj_set_ignore_layout(up.fill, true);
	lv_obj_set_size(up.fill, 0, LV_PCT(100));
	lv_obj_set_style_bg_opa(up.fill, LV_OPA_30, 0);
	lv_obj_align(up.fill, LV_ALIGN_LEFT_MID, -14, 0);
	up.label = ui_label(up.button, fonts.label, C_INK, 1, "");
	lv_obj_add_event_cb(up.button, pressed, LV_EVENT_ALL, NULL);

	up.bar = ui_box(content);
	lv_obj_set_size(up.bar, LV_PCT(100), 8);
	lv_obj_set_style_radius(up.bar, 4, 0);
	lv_obj_set_style_clip_corner(up.bar, true, 0);
	lv_obj_set_style_bg_color(up.bar, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_bg_opa(up.bar, LV_OPA_COVER, 0);
	up.bar_fill = ui_box(up.bar);
	lv_obj_set_height(up.bar_fill, 8);
	lv_obj_set_style_bg_color(up.bar_fill, lv_color_hex(C_AMBER), 0);
	lv_obj_set_style_bg_opa(up.bar_fill, LV_OPA_COVER, 0);

	bottom = ui_box(content);
	lv_obj_set_width(bottom, LV_PCT(100));
	ui_row(bottom, 8);
	lv_obj_set_flex_align(bottom, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);
	up.warn = icon_create(bottom, ICON_WARN, 18, C_AMBER, 2);
	up.note = ui_label(bottom, fonts.body15, C_MUTED, 0, "");
	lv_obj_set_flex_grow(up.note, 1);
	lv_label_set_long_mode(up.note, LV_LABEL_LONG_MODE_WRAP);
	lv_obj_set_style_text_line_space(up.note, 1, 0);

	refresh();
	ui_register(SCR_UPDATE, scr);
}

void update_refresh(const struct wifi_view *v)
{
	bool pending = update_pending(&v->update);

	up.u = v->update;
	/* Only a request this screen made carries its id here; that one is not a web request. Once the id is known
	 * or the install is over, the wait for it is too. */
	web_own_id_set(up.u.job_id);
	if (up.u.job_id[0] || !strcmp(up.u.job, "error") || !strcmp(up.u.job, "idle") ||
	    !strcmp(up.u.job, "installing") || !strcmp(up.u.job, "installed") || !strcmp(up.u.job, "restarting"))
		web_own_expect(0);
	refresh();
	panel_update_led(pending);
	device_update_mark(pending);
}
