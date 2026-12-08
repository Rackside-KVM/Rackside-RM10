/* What the screens show, and the pure functions behind it (tested in test/test_unit.c). */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <time.h>

/* The panel is 180x456 standing up; the app draws it lying down, turned a quarter to the left. */
#define SCREEN_W 456
#define SCREEN_H 180
#define PANEL_W 180
#define PANEL_H 456

struct state {
	char host[64];          /* host name, as set */
	char address[48];       /* IPv4 address of the default route, "" without one */
	bool hdmi_signal;
	int hdmi_width, hdmi_height;
	int watching;           /* video clients, -1 when unknown */
	char os_name[32];       /* from os-release */
	char os_version[32];
	char build[16];
	char serial[32];
	char model[24];         /* hardware model, for the Device tape */
	bool video_ready;       /* kvmd answers */
	bool web_ready;         /* the web server listens */
	long uptime_s;
	time_t now;             /* 0 when the clock is not set yet */
};

/* Touch point (panel axes, 0..max) to screen point. */
void touch_to_screen(int tx, int ty, int max_x, int max_y, int *x, int *y);
/* Byte offset in the panel framebuffer of screen point x, y. */
size_t screen_to_fb(int x, int y, size_t stride);

/* "MON 07 DEC 2026" */
void format_date(char *buf, size_t len, const struct tm *tm);
/* "17:39" */
void format_time(char *buf, size_t len, const struct tm *tm);
/* "3 days 4 h", "1 day 0 h", "5 h 12 min", "12 min" */
void format_uptime(char *buf, size_t len, long seconds);
/* Copy in capitals. */
void upper_copy(char *dst, size_t len, const char *src);
/* "HDMI 1920×1080" or "NO SIGNAL" */
void format_hdmi(char *buf, size_t len, const struct state *st);
/* "1 WATCHING"; "" when unknown */
void format_watching(char *buf, size_t len, int watching);
/* A clock before 2025 was not set by the network yet. */
bool clock_is_set(time_t now);
