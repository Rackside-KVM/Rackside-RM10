/* Line icons of the design, drawn with LVGL primitives on a 24-unit grid. */
#pragma once

#include "lvgl.h"

enum icon {
	ICON_BACK,
	ICON_CLOCK,
	ICON_NETWORK,
	ICON_WIFI,
	ICON_HDMI,
	ICON_SERIAL,
	ICON_DISPLAY,
	ICON_DEVICE,
	ICON_LOCK,
	ICON_EYE,
	ICON_CABLE,
	ICON_PHONE,
	ICON_PREVIEW,
	ICON_CLOSE,
	ICON_WARN,
	ICON_WAKE,
	ICON_COUNT
};

/* An icon of size x size pixels; stroke is in grid units (the design uses 2, and 2.2 for Back). */
lv_obj_t *icon_create(lv_obj_t *parent, enum icon icon, int size, uint32_t color, float stroke);
/* Changes the color of an icon made by icon_create. */
void icon_set_color(lv_obj_t *obj, uint32_t color);

/* The language flags of the app (kvm-remote Preferences.swift), 28 x 20 with 3 px corners. */
enum flag { FLAG_US, FLAG_BR };
lv_obj_t *flag_create(lv_obj_t *parent, enum flag flag);
