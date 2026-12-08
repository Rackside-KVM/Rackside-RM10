/* LVGL settings for the front screen app. Anything not set here keeps the LVGL default. */
#ifndef LV_CONF_H
#define LV_CONF_H

#define LV_USE_STDLIB_MALLOC LV_STDLIB_CLIB
#define LV_USE_STDLIB_STRING LV_STDLIB_CLIB
#define LV_USE_STDLIB_SPRINTF LV_STDLIB_CLIB

/* The panel framebuffer is XRGB8888. */
#define LV_COLOR_FORMAT_DEFAULT LV_COLOR_FORMAT_XRGB8888

#define LV_USE_OS LV_OS_NONE
#define LV_DEF_REFR_PERIOD 16
/* About 245 pixels per inch: 180 px over 20 mm. */
#define LV_DPI_DEF 245
#define LV_USE_FLOAT 1

/* The design's fonts are TrueType files, drawn at any size. */
#define LV_USE_TINY_TTF 1
/* The setup by phone's QR codes (phone.c) */
#define LV_USE_QRCODE 1
#define LV_TINY_TTF_CACHE_GLYPH_CNT 256

#define LV_USE_LOG 1
#define LV_LOG_LEVEL LV_LOG_LEVEL_WARN
#define LV_LOG_PRINTF 1

#define LV_USE_THEME_DEFAULT 0
#define LV_USE_THEME_SIMPLE 0
#define LV_BUILD_EXAMPLES 0
#define LV_BUILD_DEMOS 0

/* Lines break at spaces and these, not at "." (LVGL's default has it): versions (0.3.0) and addresses
 * (192.168.1.187) stay whole on one line. */
#define LV_TXT_BREAK_CHARS " ,;:-_)]}"

#endif
