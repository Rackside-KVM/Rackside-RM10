/* The screens, one builder and one update each. Layout follows the design canvas board by board. */
#include <stdio.h>
#include <string.h>

#include "icons.h"
#include "ui.h"

/* ---- Main: clock, host, network, video ---- */

static struct {
	lv_obj_t *host, *date, *time, *ip_led, *ip, *hdmi_led, *hdmi, *watch_item, *watching;
} m;

static lv_obj_t *led_item(lv_obj_t *parent, lv_obj_t **led, lv_obj_t **label, enum led state)
{
	lv_obj_t *item = ui_box(parent);

	ui_row(item, 7);
	*led = ui_led(item, state);
	*label = ui_label(item, fonts.mono14, C_SOFT, 1, "");
	return item;
}

static void build_main(void)
{
	lv_obj_t *scr = ui_screen(), *row;
	int32_t tape_h, clock_lh;

	m.host = ui_tape(scr, fonts.label, "");
	lv_obj_align(m.host, LV_ALIGN_TOP_LEFT, 16, 12);
	lv_obj_update_layout(m.host);
	tape_h = lv_font_get_line_height(fonts.label) + 4;

	m.date = ui_label(scr, fonts.mono14, C_MUTED, 1, "");
	lv_obj_align(m.date, LV_ALIGN_TOP_RIGHT, -16, 12 + (tape_h - lv_font_get_line_height(fonts.mono14)) / 2);

	/* The design sets the clock in a 96 px line box (line-height 1): centre the font's line in it. */
	clock_lh = lv_font_get_line_height(fonts.clock);
	m.time = ui_label(scr, fonts.clock, C_INK, -3, "");
	lv_obj_align(m.time, LV_ALIGN_TOP_LEFT, 16, 12 + tape_h + 4 + (96 - clock_lh) / 2);

	row = ui_box(scr);
	ui_row(row, 16);
	lv_obj_align(row, LV_ALIGN_BOTTOM_LEFT, 16, -12);
	led_item(row, &m.ip_led, &m.ip, LED_GREEN);
	led_item(row, &m.hdmi_led, &m.hdmi, LED_GREEN);
	m.watch_item = led_item(row, &(lv_obj_t *){ NULL }, &m.watching, LED_AMBER);

	ui_go_on_click(scr, SCR_PANEL);
	ui_register(SCR_MAIN, scr);
}

static void update_main(const struct state *st)
{
	char buf[64];
	struct tm tm;

	upper_copy(buf, sizeof(buf), st->host);
	lv_label_set_text(m.host, buf);
	if (clock_is_set(st->now)) {
		localtime_r(&st->now, &tm);
		format_date(buf, sizeof(buf), &tm);
		lv_label_set_text(m.date, buf);
		format_time(buf, sizeof(buf), &tm);
		lv_label_set_text(m.time, buf);
	} else {
		lv_label_set_text(m.date, "CLOCK NOT SET");
		lv_label_set_text(m.time, "--:--");
	}

	ui_led_set(m.ip_led, st->address[0] ? LED_GREEN : LED_OFF);
	lv_label_set_text(m.ip, st->address[0] ? st->address : "NO NETWORK");
	ui_led_set(m.hdmi_led, st->hdmi_signal ? LED_GREEN : LED_OFF);
	format_hdmi(buf, sizeof(buf), st);
	lv_label_set_text(m.hdmi, buf);
	if (st->watching > 0) {
		format_watching(buf, sizeof(buf), st->watching);
		lv_label_set_text(m.watching, buf);
		lv_obj_set_hidden(m.watch_item, false);
	} else {
		lv_obj_set_hidden(m.watch_item, true);
	}
}

/* ---- Panel: the menu ---- */

static struct {
	lv_obj_t *network, *wifi, *hdmi, *serial;
} pn;

static lv_obj_t *tile(lv_obj_t *grid, int col, int row, enum icon icon, const char *text, enum screen_id to,
		      bool with_led)
{
	lv_obj_t *t = ui_card(grid), *led = NULL;

	lv_obj_set_grid_cell(t, LV_GRID_ALIGN_STRETCH, col, 1, LV_GRID_ALIGN_STRETCH, row, 1);
	ui_column(t, 8);
	lv_obj_set_flex_align(t, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	ui_pressable(t);
	if (with_led) {
		led = ui_led(t, LED_OFF);
		lv_obj_set_ignore_layout(led, true);
		/* top: 9px; right: 9px, from the outer edge (the card has a 1 px border) */
		lv_obj_align(led, LV_ALIGN_TOP_RIGHT, -8, 8);
	}
	icon_create(t, icon, 26, C_INK, 2);
	ui_label(t, fonts.body16, C_INK, 0, text);
	if (to != SCR_COUNT)
		ui_go_on_click(t, to);
	else
		lv_obj_set_clickable(t, true);
	return led;
}

static void build_panel(void)
{
	static int32_t cols[] = { LV_GRID_FR(1), LV_GRID_FR(1), LV_GRID_FR(1), LV_GRID_FR(1), LV_GRID_TEMPLATE_LAST };
	static int32_t rows[] = { LV_GRID_FR(1), LV_GRID_FR(1), LV_GRID_TEMPLATE_LAST };
	lv_obj_t *scr = ui_screen();

	lv_obj_set_style_pad_all(scr, 6, 0);
	lv_obj_set_style_pad_row(scr, 6, 0);
	lv_obj_set_style_pad_column(scr, 6, 0);
	lv_obj_set_grid_dsc_array(scr, cols, rows);
	lv_obj_set_layout(scr, LV_LAYOUT_GRID);

	/* Screens still to come (rastreio #26) open nothing yet. */
	tile(scr, 0, 0, ICON_CLOCK, "Clock", SCR_MAIN, false);
	pn.network = tile(scr, 1, 0, ICON_NETWORK, "Network", SCR_COUNT, true);
	pn.wifi = tile(scr, 2, 0, ICON_WIFI, "Wi-Fi", SCR_COUNT, true);
	pn.hdmi = tile(scr, 3, 0, ICON_HDMI, "HDMI input", SCR_COUNT, true);
	pn.serial = tile(scr, 0, 1, ICON_SERIAL, "Serial", SCR_COUNT, true);
	tile(scr, 1, 1, ICON_DISPLAY, "Display", SCR_COUNT, false);
	tile(scr, 2, 1, ICON_DEVICE, "Device", SCR_DEVICE, false);
	tile(scr, 3, 1, ICON_LOCK, "Lock", SCR_COUNT, false);
	ui_register(SCR_PANEL, scr);
}

static void update_panel(const struct state *st)
{
	ui_led_set(pn.network, st->address[0] ? LED_GREEN : LED_OFF);
	ui_led_set(pn.wifi, LED_OFF);
	ui_led_set(pn.hdmi, st->hdmi_signal ? LED_GREEN : LED_OFF);
	ui_led_set(pn.serial, LED_OFF);
}

/* ---- Device ---- */

static struct {
	lv_obj_t *model, *system, *build, *serial, *uptime, *web;
} dv;

static lv_obj_t *field(lv_obj_t *grid, int col, int row, const char *name, const lv_font_t *font)
{
	lv_obj_t *cell = ui_box(grid), *value;

	lv_obj_set_grid_cell(cell, LV_GRID_ALIGN_STRETCH, col, 1, LV_GRID_ALIGN_START, row, 1);
	ui_column(cell, 0);
	ui_label(cell, fonts.label, C_MUTED, 2, name);
	value = ui_label(cell, font, C_INK, 0, "");
	lv_obj_set_width(value, LV_PCT(100));
	lv_label_set_long_mode(value, LV_LABEL_LONG_MODE_DOTS);
	return value;
}

static void build_device(void)
{
	static int32_t cols[] = { LV_GRID_FR(1), LV_GRID_FR(1), LV_GRID_TEMPLATE_LAST };
	static int32_t rows[] = { LV_GRID_CONTENT, LV_GRID_CONTENT, LV_GRID_TEMPLATE_LAST };
	lv_obj_t *scr, *content, *head, *dl, *web;

	content = ui_back_screen(&scr, SCR_PANEL);

	head = ui_box(content);
	lv_obj_set_width(head, LV_PCT(100));
	ui_row(head, 10);
	lv_obj_set_flex_align(head, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	ui_label(head, fonts.title, C_INK, 0, "Device");
	dv.model = ui_tape(head, fonts.small, "");
	lv_obj_set_style_pad_hor(dv.model, 6, 0);

	dl = ui_card(content);
	lv_obj_set_width(dl, LV_PCT(100));
	lv_obj_set_style_pad_ver(dl, 6, 0);
	lv_obj_set_style_pad_hor(dl, 12, 0);
	lv_obj_set_style_pad_row(dl, 4, 0);
	lv_obj_set_style_pad_column(dl, 14, 0);
	lv_obj_set_grid_dsc_array(dl, cols, rows);
	lv_obj_set_layout(dl, LV_LAYOUT_GRID);
	dv.system = field(dl, 0, 0, "SYSTEM", fonts.body17);
	dv.build = field(dl, 1, 0, "BUILD", fonts.mono16);
	dv.serial = field(dl, 0, 1, "SERIAL", fonts.mono16);
	dv.uptime = field(dl, 1, 1, "UP FOR", fonts.body17);

	web = ui_box(content);
	lv_obj_set_width(web, LV_PCT(100));
	/* "WEB " in the design: the space, one mono character wide. */
	ui_row(web, 8);
	ui_label(web, fonts.mono14, C_MUTED, 0, "WEB");
	dv.web = ui_label(web, fonts.mono14, C_AMBER, 0, "");
	lv_obj_set_flex_grow(dv.web, 1);
	lv_label_set_long_mode(dv.web, LV_LABEL_LONG_MODE_DOTS);

	ui_register(SCR_DEVICE, scr);
}

static void update_device(const struct state *st)
{
	char buf[96];

	upper_copy(buf, sizeof(buf), st->model);
	lv_label_set_text(dv.model, buf);
	snprintf(buf, sizeof(buf), "%s%s%s", st->os_name, st->os_version[0] ? " " : "", st->os_version);
	lv_label_set_text(dv.system, buf);
	lv_label_set_text(dv.build, st->build);
	lv_label_set_text(dv.serial, st->serial);
	format_uptime(buf, sizeof(buf), st->uptime_s);
	lv_label_set_text(dv.uptime, buf);
	if (st->address[0])
		snprintf(buf, sizeof(buf), "https://%s", st->address);
	else
		snprintf(buf, sizeof(buf), "no network");
	lv_label_set_text(dv.web, buf);
}

/* ---- Booting ---- */

#define STEPS 4
static struct {
	lv_obj_t *name, *leds[STEPS], *labels[STEPS], *message, *version, *rack_amber;
} bt;
static lv_obj_t *blinking[STEPS + 1];

static void blink(lv_timer_t *t)
{
	static bool dim;
	size_t i;

	dim = !dim;
	for (i = 0; i < sizeof(blinking) / sizeof(blinking[0]); i++)
		if (blinking[i])
			lv_obj_set_style_opa(blinking[i], dim ? 64 : LV_OPA_COVER, 0);
}

static void draw_vents(lv_event_t *e)
{
	lv_obj_t *obj = lv_event_get_target_obj(e);
	lv_layer_t *layer = lv_event_get_layer(e);
	lv_draw_rect_dsc_t d;
	lv_area_t box, bar;

	lv_obj_get_coords(obj, &box);
	lv_draw_rect_dsc_init(&d);
	d.bg_color = lv_color_hex(C_EDGE);
	for (bar.x1 = box.x1; bar.x1 <= box.x2; bar.x1 += 6) {
		bar.x2 = LV_MIN(bar.x1 + 2, box.x2);
		bar.y1 = box.y1;
		bar.y2 = box.y2;
		lv_draw_rect(layer, &d, &bar);
	}
}

static lv_obj_t *screw(lv_obj_t *parent)
{
	lv_obj_t *s = ui_box(parent);

	lv_obj_set_size(s, 8, 8);
	lv_obj_set_style_radius(s, LV_RADIUS_CIRCLE, 0);
	lv_obj_set_style_bg_color(s, lv_color_hex(C_EDGE), 0);
	lv_obj_set_style_bg_opa(s, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(s, lv_color_hex(C_SCREW), 0);
	lv_obj_set_style_border_width(s, 1, 0);
	return s;
}

static const char *const step_names[STEPS] = { "SYSTEM", "NETWORK", "VIDEO", "WEB" };
static const char *const step_messages[STEPS] = {
	"Starting the system…", "Waiting for the network…", "Starting the video capture…",
	"Starting the web page…"
};

static void build_booting(void)
{
	static int32_t cols[] = { LV_GRID_FR(1), LV_GRID_FR(1), LV_GRID_FR(1), LV_GRID_FR(1), LV_GRID_TEMPLATE_LAST };
	static int32_t rows[] = { LV_GRID_CONTENT, LV_GRID_TEMPLATE_LAST };
	lv_obj_t *scr = ui_screen(), *rack, *vents, *steps, *foot;
	int i;

	lv_obj_set_style_pad_hor(scr, 22, 0);
	ui_column(scr, 16);
	lv_obj_set_flex_align(scr, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_START, LV_FLEX_ALIGN_START);

	rack = ui_box(scr);
	lv_obj_set_size(rack, LV_PCT(100), 50);
	lv_obj_set_style_bg_color(rack, lv_color_hex(C_RACK), 0);
	lv_obj_set_style_bg_opa(rack, LV_OPA_COVER, 0);
	lv_obj_set_style_border_color(rack, lv_color_hex(C_RACK_EDGE), 0);
	lv_obj_set_style_border_width(rack, 1, 0);
	lv_obj_set_style_radius(rack, 4, 0);
	lv_obj_set_style_pad_hor(rack, 12, 0);
	ui_row(rack, 12);
	screw(rack);
	bt.name = ui_tape(rack, fonts.label, "");
	lv_obj_set_style_pad_hor(bt.name, 8, 0);
	lv_obj_set_style_pad_ver(bt.name, 3, 0);
	vents = ui_box(rack);
	lv_obj_set_height(vents, 16);
	lv_obj_set_flex_grow(vents, 1);
	lv_obj_add_event_cb(vents, draw_vents, LV_EVENT_DRAW_MAIN, NULL);
	ui_led(rack, LED_GREEN);
	bt.rack_amber = ui_led(rack, LED_AMBER);
	blinking[STEPS] = bt.rack_amber;
	screw(rack);

	steps = ui_box(scr);
	lv_obj_set_width(steps, LV_PCT(100));
	lv_obj_set_style_pad_column(steps, 8, 0);
	lv_obj_set_grid_dsc_array(steps, cols, rows);
	lv_obj_set_layout(steps, LV_LAYOUT_GRID);
	for (i = 0; i < STEPS; i++) {
		lv_obj_t *item = ui_box(steps);

		lv_obj_set_grid_cell(item, LV_GRID_ALIGN_START, i, 1, LV_GRID_ALIGN_CENTER, 0, 1);
		ui_row(item, 7);
		bt.leds[i] = ui_led(item, LED_OFF);
		bt.labels[i] = ui_label(item, fonts.label, C_DIM, 1, step_names[i]);
	}

	foot = ui_box(scr);
	lv_obj_set_width(foot, LV_PCT(100));
	ui_row(foot, 10);
	lv_obj_set_flex_align(foot, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_CENTER, LV_FLEX_ALIGN_CENTER);
	bt.message = ui_label(foot, fonts.body15, C_MUTED, 0, "");
	bt.version = ui_label(foot, fonts.mono13, C_MUTED, 0, "");

	lv_timer_create(blink, 550, NULL);
	ui_register(SCR_BOOTING, scr);
}

/* Booting steps, done in order: system (this app runs), network, video, web. */
static int boot_step(const struct state *st)
{
	if (!st->address[0])
		return 1;
	if (!st->video_ready)
		return 2;
	if (!st->web_ready)
		return 3;
	return STEPS;
}

static void update_booting(const struct state *st)
{
	char buf[96];
	int step = boot_step(st), i;

	upper_copy(buf, sizeof(buf), st->os_name);
	lv_label_set_text(bt.name, buf);
	for (i = 0; i < STEPS; i++) {
		lv_obj_set_style_opa(bt.leds[i], LV_OPA_COVER, 0);
		blinking[i] = NULL;
		if (i < step) {
			ui_led_set(bt.leds[i], LED_GREEN);
			lv_obj_set_style_text_color(bt.labels[i], lv_color_hex(C_SOFT), 0);
		} else if (i == step) {
			ui_led_set(bt.leds[i], LED_AMBER);
			lv_obj_set_style_text_color(bt.labels[i], lv_color_hex(C_INK), 0);
			blinking[i] = bt.leds[i];
		} else {
			ui_led_set(bt.leds[i], LED_OFF);
			lv_obj_set_style_text_color(bt.labels[i], lv_color_hex(C_DIM), 0);
		}
	}
	lv_label_set_text(bt.message, step < STEPS ? step_messages[step] : "Ready");
	if (st->os_version[0])
		snprintf(buf, sizeof(buf), "%s · %s", st->os_version, st->build);
	else
		snprintf(buf, sizeof(buf), "%s", st->build);
	lv_label_set_text(bt.version, buf);
}

/* ---- Hardware error ---- */

static struct {
	lv_obj_t *part, *title, *text, *button, *fill, *label;
	bool done;
} er;

static void fill_width(void *obj, int32_t v)
{
	lv_obj_set_width(obj, v);
}

static void hold_done(lv_anim_t *a)
{
	er.done = true;
	lv_label_set_text(er.label, "Restarting…");
	if (ui_restart_cb)
		ui_restart_cb();
}

static void hold(lv_event_t *e)
{
	lv_event_code_t code = lv_event_get_code(e);

	if (er.done)
		return;
	if (code == LV_EVENT_PRESSED) {
		lv_anim_t a;

		lv_anim_init(&a);
		lv_anim_set_var(&a, er.fill);
		lv_anim_set_exec_cb(&a, fill_width);
		lv_anim_set_values(&a, 0, lv_obj_get_width(er.button));
		lv_anim_set_duration(&a, 1000);
		lv_anim_set_completed_cb(&a, hold_done);
		lv_anim_start(&a);
	} else {
		lv_anim_delete(er.fill, fill_width);
		lv_obj_set_width(er.fill, 0);
	}
}

static void build_error(void)
{
	lv_obj_t *scr = ui_screen(), *part, *bottom;

	lv_obj_set_style_pad_ver(scr, 12, 0);
	lv_obj_set_style_pad_hor(scr, 16, 0);
	ui_column(scr, 6);

	part = ui_box(scr);
	ui_row(part, 8);
	ui_led(part, LED_RED);
	er.part = ui_label(part, fonts.label, C_RED, 2, "");
	er.title = ui_label(scr, fonts.title, C_INK, 0, "");
	er.text = ui_label(scr, fonts.body15, C_SOFT, 0, "");
	lv_obj_set_width(er.text, LV_PCT(100));
	lv_label_set_long_mode(er.text, LV_LABEL_LONG_MODE_WRAP);

	/* margin-top: auto */
	lv_obj_set_flex_grow(ui_box(scr), 1);
	bottom = ui_box(scr);
	lv_obj_set_width(bottom, LV_PCT(100));
	ui_row(bottom, 12);

	er.button = ui_box(bottom);
	lv_obj_set_height(er.button, 48);
	lv_obj_set_style_pad_hor(er.button, 22, 0);
	lv_obj_set_style_radius(er.button, 12, 0);
	lv_obj_set_style_clip_corner(er.button, true, 0);
	lv_obj_set_style_bg_color(er.button, lv_color_hex(C_AMBER), 0);
	lv_obj_set_style_bg_opa(er.button, LV_OPA_COVER, 0);
	lv_obj_set_clickable(er.button, true);
	ui_row(er.button, 0);
	er.fill = ui_box(er.button);
	lv_obj_set_ignore_layout(er.fill, true);
	lv_obj_set_size(er.fill, 0, 48);
	lv_obj_set_pos(er.fill, -22, 0);
	lv_obj_set_style_bg_color(er.fill, lv_color_hex(C_ON_AMBER), 0);
	lv_obj_set_style_bg_opa(er.fill, 56, 0);
	er.label = ui_label(er.button, fonts.button, C_ON_AMBER, 0, "Hold to restart");
	lv_obj_add_event_cb(er.button, hold, LV_EVENT_PRESSED, NULL);
	lv_obj_add_event_cb(er.button, hold, LV_EVENT_RELEASED, NULL);
	lv_obj_add_event_cb(er.button, hold, LV_EVENT_PRESS_LOST, NULL);
	ui_label(bottom, fonts.body14, C_MUTED, 0, "Hold 1 s, like the power button");

	ui_set_error("HARDWARE · LT6911C", "Video capture is not answering",
		     "The capture chip did not respond after 3 tries. The web page still works, without video.");
	ui_register(SCR_ERROR, scr);
}

void ui_set_error(const char *part, const char *title, const char *text)
{
	lv_label_set_text(er.part, part);
	lv_label_set_text(er.title, title);
	lv_label_set_text(er.text, text);
}

/* ---- All screens ---- */

void ui_init(enum screen_id first)
{
	build_booting();
	build_main();
	build_panel();
	build_device();
	build_error();
	ui_show(first);
}

void ui_update(const struct state *st)
{
	update_booting(st);
	update_main(st);
	update_panel(st);
	update_device(st);
}
