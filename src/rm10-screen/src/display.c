/* Display: light, the time before the screen turns off, the language and the PIN, as the canvas board
 * Display draws them. */
#include <stdio.h>
#include <string.h>

#include "ui.h"

struct ui_display_ops ui_display_ops;

static struct settings cur = { .lang = LANG_EN, .brightness = BRIGHTNESS_DEFAULT, .sleep_s = SLEEP_DEFAULT };

static struct {
	lv_obj_t *slider, *value, *sleep[4], *lang[LANG_COUNT], *track, *knob, *tz_name, *tz_off;
} dp;

static struct {
	bool known;
	char zone[48];
	int offset;
} tzv;

const struct settings *ui_settings(void)
{
	return &cur;
}

static bool change(bool save)
{
	return !ui_display_ops.change || ui_display_ops.change(&cur, save);
}

bool ui_settings_change(const struct settings *s, bool save)
{
	cur = *s;
	return change(save);
}

/* A choice button: selected has the amber edge (canvas: 1.5px, here 2). */
static void choice_style(lv_obj_t *b, bool on)
{
	lv_obj_set_style_bg_color(b, lv_color_hex(on ? C_SELECTED : C_CARD), 0);
	lv_obj_set_style_border_color(b, lv_color_hex(on ? C_AMBER : C_EDGE), 0);
	lv_obj_set_style_border_width(b, on ? 2 : 1, 0);
}

static void show_values(void)
{
	char buf[8];
	bool on;
	int i;

	if (!dp.slider)
		return;
	lv_slider_set_value(dp.slider, cur.brightness, LV_ANIM_OFF);
	snprintf(buf, sizeof(buf), "%d%%", cur.brightness);
	lv_label_set_text(dp.value, buf);
	for (i = 0; i < 4; i++)
		choice_style(dp.sleep[i], settings_sleep_choices[i] == cur.sleep_s);
	for (i = 0; i < LANG_COUNT; i++)
		choice_style(dp.lang[i], i == (int)cur.lang);
	on = settings_has_pin(&cur);
	lv_obj_set_style_bg_color(dp.track, lv_color_hex(on ? C_AMBER : C_OFF), 0);
	lv_obj_set_style_bg_color(dp.knob, lv_color_hex(on ? 0xFFFFFF : C_INK), 0);
	lv_obj_align(dp.knob, on ? LV_ALIGN_RIGHT_MID : LV_ALIGN_LEFT_MID, on ? -3 : 3, 0);
}

static void show_tz(void)
{
	char buf[48];

	if (!dp.tz_name)
		return;
	if (!tzv.known) {
		lv_label_set_text(dp.tz_name, "…");
		lv_label_set_text(dp.tz_off, "");
		return;
	}
	format_zone(buf, sizeof(buf), tzv.zone, 0);
	lv_label_set_text(dp.tz_name, buf);
	format_utc_offset(buf, sizeof(buf), tzv.offset);
	lv_label_set_text(dp.tz_off, strcmp(tzv.zone, "UTC") ? buf : "");
}

void display_tz(const char *zone, int offset)
{
	tzv.known = zone != NULL;
	snprintf(tzv.zone, sizeof(tzv.zone), "%s", zone ? zone : "");
	tzv.offset = offset;
	show_tz();
}

void display_set(const struct settings *s)
{
	cur = *s;
	show_values();
}

static void slid(lv_event_t *e)
{
	cur.brightness = lv_slider_get_value(dp.slider);
	show_values();
	change(lv_event_get_code(e) == LV_EVENT_RELEASED);
}

static void picked_sleep(lv_event_t *e)
{
	cur.sleep_s = settings_sleep_choices[(intptr_t)lv_event_get_user_data(e)];
	show_values();
	change(true);
}

static void picked_lang(lv_event_t *e)
{
	enum lang l = (enum lang)(intptr_t)lv_event_get_user_data(e);

	if (l == cur.lang)
		return;
	cur.lang = l;
	show_values();
	change(true);
}

/* On: set a PIN (typed twice on the PIN pad). Off: drop it; whoever is here is past the lock already. */
static void toggled_pin(lv_event_t *e)
{
	if (settings_has_pin(&cur)) {
		settings_set_pin(&cur, NULL);
		show_values();
		change(true);
	} else {
		lock_new_pin(SCR_DISPLAY);
	}
}

static lv_obj_t *caption(lv_obj_t *parent, enum text t)
{
	return ui_label(parent, fonts.label, C_MUTED, 2, tx(t));
}

/* A row of equal choice buttons, 48 high (canvas: grid with gap 6). */
static lv_obj_t *choices(lv_obj_t *parent)
{
	lv_obj_t *row = ui_box(parent);

	lv_obj_set_width(row, LV_PCT(100));
	ui_row(row, 6);
	return row;
}

static lv_obj_t *choice(lv_obj_t *row, const char *text, lv_event_cb_t cb, intptr_t value)
{
	lv_obj_t *b = ui_box(row), *l;

	lv_obj_set_layout(b, LV_LAYOUT_FLEX);
	lv_obj_set_flex_flow(b, LV_FLEX_FLOW_ROW);
	lv_obj_set_flex_align(b, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	lv_obj_set_style_pad_column(b, 10, 0);

	lv_obj_set_height(b, 48);
	lv_obj_set_flex_grow(b, 1);
	lv_obj_set_style_radius(b, 10, 0);
	lv_obj_set_style_bg_opa(b, LV_OPA_COVER, 0);
	lv_obj_set_style_bg_color(b, lv_color_hex(0x22201E), LV_STATE_PRESSED);
	lv_obj_set_clickable(b, true);
	lv_obj_add_event_cb(b, cb, LV_EVENT_CLICKED, (void *)value);
	l = ui_label(b, fonts.body16, C_INK, 0, text);
	(void)l;
	return b;
}

void display_build(void)
{
	static const char *const lang_names[LANG_COUNT] = { "English", "Português" };
	lv_obj_t *scr, *content, *list, *row, *group;
	char buf[16];
	int i;

	content = ui_back_screen(&scr, SCR_PANEL);
	lv_obj_set_style_pad_right(content, 0, 0);
	lv_obj_set_style_pad_bottom(content, 0, 0);
	ui_column(content, 6);
	ui_label(content, fonts.title, C_INK, 0, tx(T_DISPLAY));

	list = ui_box(content);
	lv_obj_set_width(list, LV_PCT(100));
	lv_obj_set_flex_grow(list, 1);
	lv_obj_set_style_pad_right(list, 14, 0);
	lv_obj_set_style_pad_bottom(list, 10, 0);
	lv_obj_set_scrollable(list, true);
	lv_obj_set_scroll_dir(list, LV_DIR_VER);
	lv_obj_set_scrollbar_mode(list, LV_SCROLLBAR_MODE_OFF);
	ui_column(list, 10);

	/* LIGHT, the slider (40 high to touch) and the value. */
	row = ui_box(list);
	lv_obj_set_size(row, LV_PCT(100), 40);
	ui_row(row, 12);
	caption(row, T_LIGHT);
	dp.slider = lv_slider_create(row);
	lv_obj_set_height(dp.slider, 6);
	lv_obj_set_flex_grow(dp.slider, 1);
	lv_obj_set_ext_click_area(dp.slider, 17);
	lv_slider_set_range(dp.slider, BRIGHTNESS_MIN, 100);
	lv_obj_set_style_bg_color(dp.slider, lv_color_hex(C_OFF), LV_PART_MAIN);
	lv_obj_set_style_bg_opa(dp.slider, LV_OPA_COVER, LV_PART_MAIN);
	lv_obj_set_style_radius(dp.slider, 3, LV_PART_MAIN);
	lv_obj_set_style_bg_color(dp.slider, lv_color_hex(C_AMBER), LV_PART_INDICATOR);
	lv_obj_set_style_bg_opa(dp.slider, LV_OPA_COVER, LV_PART_INDICATOR);
	lv_obj_set_style_radius(dp.slider, 3, LV_PART_INDICATOR);
	lv_obj_set_style_bg_color(dp.slider, lv_color_hex(C_AMBER), LV_PART_KNOB);
	lv_obj_set_style_bg_opa(dp.slider, LV_OPA_COVER, LV_PART_KNOB);
	lv_obj_set_style_radius(dp.slider, LV_RADIUS_CIRCLE, LV_PART_KNOB);
	lv_obj_set_style_pad_all(dp.slider, 7, LV_PART_KNOB);
	lv_obj_add_event_cb(dp.slider, slid, LV_EVENT_VALUE_CHANGED, NULL);
	lv_obj_add_event_cb(dp.slider, slid, LV_EVENT_RELEASED, NULL);
	dp.value = ui_label(row, fonts.mono16, C_INK, 0, "");
	lv_obj_set_width(dp.value, 48);
	lv_obj_set_style_text_align(dp.value, LV_TEXT_ALIGN_RIGHT, 0);

	group = ui_box(list);
	lv_obj_set_width(group, LV_PCT(100));
	ui_column(group, 6);
	caption(group, T_TURN_OFF_AFTER);
	row = choices(group);
	for (i = 0; i < 4; i++) {
		int s = settings_sleep_choices[i];

		if (!s)
			snprintf(buf, sizeof(buf), "%s", tx(T_NEVER));
		else if (s < 60)
			snprintf(buf, sizeof(buf), "%d s", s);
		else
			snprintf(buf, sizeof(buf), "%d min", s / 60);
		dp.sleep[i] = choice(row, buf, picked_sleep, i);
	}

	group = ui_box(list);
	lv_obj_set_width(group, LV_PCT(100));
	ui_column(group, 6);
	caption(group, T_LANGUAGE);
	row = choices(group);
	for (i = 0; i < LANG_COUNT; i++) {
		dp.lang[i] = choice(row, lang_names[i], picked_lang, i);
		/* The app's flag before the name (canvas board Display). */
		lv_obj_move_to_index(flag_create(dp.lang[i], i == LANG_PT ? FLAG_BR : FLAG_US), 0);
	}

	/* TIME ZONE: the zone in use, opens the list. */
	group = ui_box(list);
	lv_obj_set_width(group, LV_PCT(100));
	ui_column(group, 6);
	caption(group, T_TIME_ZONE);
	row = ui_card(group);
	lv_obj_set_size(row, LV_PCT(100), 48);
	lv_obj_set_style_radius(row, 10, 0);
	lv_obj_set_style_pad_hor(row, 12, 0);
	lv_obj_set_style_pad_ver(row, 0, 0);
	ui_row(row, 10);
	ui_pressable(row);
	ui_go_on_click(row, SCR_TIMEZONE);
	dp.tz_name = ui_label(row, fonts.body16, C_INK, 0, "");
	lv_obj_set_flex_grow(dp.tz_name, 1);
	lv_label_set_long_mode(dp.tz_name, LV_LABEL_LONG_MODE_DOTS);
	dp.tz_off = ui_label(row, fonts.mono14, C_MUTED, 0, "");
	ui_label(row, fonts.body17, C_MUTED, 0, "\u203A");
	show_tz();

	/* Lock with PIN, and its switch */
	row = ui_card(list);
	lv_obj_set_width(row, LV_PCT(100));
	lv_obj_set_style_radius(row, 10, 0);
	lv_obj_set_style_pad_hor(row, 12, 0);
	lv_obj_set_style_pad_ver(row, 8, 0);
	ui_row(row, 12);
	group = ui_box(row);
	lv_obj_set_flex_grow(group, 1);
	ui_column(group, 0);
	ui_label(group, fonts.body17, C_INK, 0, tx(T_LOCK_WITH_PIN));
	ui_label(group, fonts.body14, C_MUTED, 0, tx(T_LOCK_HINT));
	dp.track = ui_box(row);
	lv_obj_set_size(dp.track, 52, 32);
	lv_obj_set_style_radius(dp.track, 16, 0);
	lv_obj_set_style_bg_opa(dp.track, LV_OPA_COVER, 0);
	lv_obj_set_ext_click_area(dp.track, 8);
	lv_obj_set_clickable(dp.track, true);
	lv_obj_add_event_cb(dp.track, toggled_pin, LV_EVENT_CLICKED, NULL);
	dp.knob = ui_box(dp.track);
	lv_obj_set_size(dp.knob, 26, 26);
	lv_obj_set_style_radius(dp.knob, 13, 0);
	lv_obj_set_style_bg_opa(dp.knob, LV_OPA_COVER, 0);

	show_values();
	ui_register(SCR_DISPLAY, scr);
}
