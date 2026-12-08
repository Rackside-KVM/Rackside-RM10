/* Time zone: a region, then a city, as the canvas board TimeZone draws them. The list comes from the
 * extras (the system's zone table with each offset now); picking sets the zone at once. */
#include <stdio.h>
#include <string.h>

#include "ui.h"

struct ui_tz_ops ui_tz_ops;

static const char *const regions[] = {
	"America", "Europe", "Asia", "Africa", "Australia", "Pacific", "Atlantic", "Indian", "Antarctica", "Arctic", "UTC",
};
#define N_REGIONS ((int)(sizeof(regions) / sizeof(regions[0])))

static struct {
	lv_obj_t *heading, *now, *list;
	int region;                 /* -1: the regions */
	char zone[48];              /* in use */
	int offset;
	bool known;
	unsigned seq;
	int count;
} tz = { .region = -1 };

static struct tz_zone zones[TZ_MAX];

static bool in_region(const char *zone, int r)
{
	size_t n = strlen(regions[r]);

	return !strncmp(zone, regions[r], n) && zone[n] == '/';
}

static void fill(void);

static void picked_region(lv_event_t *e)
{
	int r = (int)(intptr_t)lv_event_get_user_data(e);

	if (!strcmp(regions[r], "UTC")) {
		if (ui_tz_ops.set)
			ui_tz_ops.set("UTC");
		snprintf(tz.zone, sizeof(tz.zone), "UTC");
		tz.offset = 0;
		tz.known = true;
		display_tz(tz.zone, tz.offset);
	} else {
		tz.region = r;
	}
	fill();
}

static void picked_city(lv_event_t *e)
{
	int i = (int)(intptr_t)lv_event_get_user_data(e);

	if (i < 0 || i >= tz.count)
		return;
	if (ui_tz_ops.set)
		ui_tz_ops.set(zones[i].name);
	snprintf(tz.zone, sizeof(tz.zone), "%s", zones[i].name);
	tz.offset = zones[i].offset;
	tz.known = true;
	display_tz(tz.zone, tz.offset);
	tz.region = -1;
	fill();
}

static void back(lv_event_t *e)
{
	if (tz.region >= 0) {
		tz.region = -1;
		fill();
	} else {
		ui_show(SCR_DISPLAY);
	}
}

/* A 44-high row: the name and, on the right, the offset or a mark. The one in use has the amber edge. */
static void row(const char *name, const char *right, bool on, lv_event_cb_t cb, intptr_t value)
{
	lv_obj_t *b = ui_box(tz.list), *l;

	lv_obj_set_size(b, LV_PCT(100), 44);
	lv_obj_set_style_radius(b, 10, 0);
	lv_obj_set_style_pad_hor(b, 12, 0);
	lv_obj_set_style_bg_opa(b, LV_OPA_COVER, 0);
	lv_obj_set_style_bg_color(b, lv_color_hex(on ? C_SELECTED : C_CARD), 0);
	lv_obj_set_style_bg_color(b, lv_color_hex(0x22201E), LV_STATE_PRESSED);
	lv_obj_set_style_border_color(b, lv_color_hex(on ? C_AMBER : C_EDGE), 0);
	lv_obj_set_style_border_width(b, on ? 2 : 1, 0);
	ui_row(b, 10);
	l = ui_label(b, fonts.body17, C_INK, 0, name);
	lv_obj_set_flex_grow(l, 1);
	lv_label_set_long_mode(l, LV_LABEL_LONG_MODE_DOTS);
	ui_label(b, fonts.mono14, C_MUTED, 0, right);
	if (cb) {
		lv_obj_set_clickable(b, true);
		lv_obj_add_event_cb(b, cb, LV_EVENT_CLICKED, (void *)value);
	}
}

static void show_now(void)
{
	char name[48], off[16], buf[72];

	if (!tz.known) {
		lv_label_set_text(tz.now, "…");
		return;
	}
	format_zone(name, sizeof(name), tz.zone, 9);
	format_utc_offset(off, sizeof(off), tz.offset);
	if (strcmp(tz.zone, "UTC"))
		snprintf(buf, sizeof(buf), "%s · %s", name, off);
	else
		snprintf(buf, sizeof(buf), "UTC");
	lv_label_set_text(tz.now, buf);
}

static void fill(void)
{
	char name[48], off[16];
	int i, shown = 0;

	if (!tz.list)
		return;
	lv_obj_clean(tz.list);
	lv_label_set_text(tz.heading, tz.region >= 0 ? regions[tz.region] : tx(T_TIME_ZONE_TITLE));
	show_now();
	if (tz.region < 0) {
		for (i = 0; i < N_REGIONS; i++) {
			bool on = tz.known && (in_region(tz.zone, i) || !strcmp(tz.zone, regions[i]));

			row(regions[i], on ? "●" : "›", on, picked_region, i);
		}
	} else {
		for (i = 0; i < tz.count; i++) {
			if (!in_region(zones[i].name, tz.region))
				continue;
			format_zone(name, sizeof(name), zones[i].name, 1);
			format_utc_offset(off, sizeof(off), zones[i].offset);
			row(name, off, tz.known && !strcmp(zones[i].name, tz.zone), picked_city, i);
			shown++;
		}
		if (!shown)
			row("…", "", false, NULL, 0);
	}
	lv_obj_scroll_to_y(tz.list, 0, LV_ANIM_OFF);
	/* The zone in use in view. */
	for (i = 0; i < (int)lv_obj_get_child_count(tz.list); i++) {
		lv_obj_t *c = lv_obj_get_child(tz.list, i);

		if (lv_obj_get_style_border_width(c, 0) == 2) {
			lv_obj_update_layout(tz.list);
			lv_obj_scroll_to_view(c, LV_ANIM_OFF);
			break;
		}
	}
}

static void shown(lv_event_t *e)
{
	tz.region = -1;
	if (ui_tz_ops.want_zones)
		ui_tz_ops.want_zones();
	fill();
}

void timezone_update(const struct wifi_view *v)
{
	bool changed = v->tz_known != tz.known || strcmp(v->tz_zone, tz.zone) || v->tz_offset != tz.offset;

	tz.known = v->tz_known;
	snprintf(tz.zone, sizeof(tz.zone), "%s", v->tz_zone);
	tz.offset = v->tz_offset;
	display_tz(tz.known ? tz.zone : NULL, tz.offset);
	if (v->zones_seq != tz.seq && ui_tz_ops.zones) {
		tz.seq = v->zones_seq;
		tz.count = ui_tz_ops.zones(zones, TZ_MAX);
		changed = true;
	}
	if (changed && tz.list && lv_screen_active() == lv_obj_get_screen(tz.list))
		fill();
}

void timezone_build(void)
{
	lv_obj_t *scr, *content, *head;

	content = ui_back_screen(&scr, SCR_COUNT);
	lv_obj_add_event_cb(lv_obj_get_child(scr, 0), back, LV_EVENT_CLICKED, NULL);
	lv_obj_set_style_pad_right(content, 0, 0);
	lv_obj_set_style_pad_bottom(content, 0, 0);
	ui_column(content, 6);

	head = ui_box(content);
	lv_obj_set_width(head, LV_PCT(100));
	lv_obj_set_style_pad_right(head, 14, 0);
	ui_row(head, 10);
	lv_obj_set_flex_align(head, LV_FLEX_ALIGN_SPACE_BETWEEN, LV_FLEX_ALIGN_END, LV_FLEX_ALIGN_END);
	tz.heading = ui_label(head, fonts.title, C_INK, 0, "");
	tz.now = ui_label(head, fonts.mono14, C_MUTED, 0, "");
	lv_obj_set_style_pad_bottom(tz.now, 3, 0);

	tz.list = ui_box(content);
	lv_obj_set_width(tz.list, LV_PCT(100));
	lv_obj_set_flex_grow(tz.list, 1);
	lv_obj_set_style_pad_right(tz.list, 14, 0);
	lv_obj_set_style_pad_bottom(tz.list, 10, 0);
	lv_obj_set_scrollable(tz.list, true);
	lv_obj_set_scroll_dir(tz.list, LV_DIR_VER);
	lv_obj_set_scrollbar_mode(tz.list, LV_SCROLLBAR_MODE_OFF);
	ui_column(tz.list, 6);

	lv_obj_add_event_cb(scr, shown, LV_EVENT_SCREEN_LOAD_START, NULL);
	tz.region = -1;
	fill();
	ui_register(SCR_TIMEZONE, scr);
}
