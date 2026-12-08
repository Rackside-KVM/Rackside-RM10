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
	ICON_CLOSE,
	ICON_COUNT
};

/* An icon of size x size pixels; stroke is in grid units (the design uses 2, and 2.2 for Back). */
lv_obj_t *icon_create(lv_obj_t *parent, enum icon icon, int size, uint32_t color, float stroke);
