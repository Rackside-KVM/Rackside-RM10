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

enum lang { LANG_EN, LANG_PT, LANG_COUNT };

/* How the device reaches the network: the interface of the default route. */
enum net_kind { NET_NONE, NET_WIFI, NET_CABLE };

struct state {
	char host[64];          /* host name, as set */
	char address[48];       /* IPv4 address of the default route, "" without one */
	enum net_kind net;
	char ssid[33];          /* Wi-Fi network, when net is NET_WIFI */
	int signal_dbm;         /* Wi-Fi signal level, 0 when unknown */
	int link_mbps;          /* cable speed, 0 when unknown */
	int temp_c;             /* processor temperature */
	bool temp_known;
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

/* Wi-Fi setup, as the extras API reports it */
enum wifi_sec { SEC_OPEN, SEC_PSK, SEC_SAE, SEC_OTHER };

struct wifi_net {
	char ssid[33];
	int signal;             /* percent */
	enum wifi_sec sec;
	bool saved;
	int saved_id;           /* wpa_supplicant's id, when saved */
	bool current;           /* the device is on it */
};

#define WIFI_MAX 20

enum job_state { JOB_IDLE, JOB_RUNNING, JOB_DONE, JOB_FAILED };

struct wifi_view {
	bool scanning, scanned, scan_failed;
	int count;
	struct wifi_net nets[WIFI_MAX];
	char first_saved[33];   /* the saved network tried first, "" with none */
	bool cable_carrier;
	enum job_state job;
	char job_ssid[33];
	char job_error[96];
};

/* Touch point (panel axes, 0..max) to screen point. */
void touch_to_screen(int tx, int ty, int max_x, int max_y, int *x, int *y);
/* Byte offset in the panel framebuffer of screen point x, y. */
size_t screen_to_fb(int x, int y, size_t stride);

/* "MON 07 DEC", "SEG 07 DEZ" */
void format_date(char *buf, size_t len, const struct tm *tm, enum lang lang);
/* "17:39" */
void format_time(char *buf, size_t len, const struct tm *tm);
/* "3 days 4 h", "1 day 0 h", "5 h 12 min", "12 min"; "3 dias 4 h" in Portuguese */
void format_uptime(char *buf, size_t len, long seconds, enum lang lang);
/* "3 d 4 h", "5 h 12 min", "12 min": the same in both languages */
void format_uptime_short(char *buf, size_t len, long seconds);
/* Copy in capitals. */
void upper_copy(char *dst, size_t len, const char *src);
/* "HDMI 1920×1080", or "NO SIGNAL" / "SEM SINAL" */
void format_hdmi(char *buf, size_t len, const struct state *st, enum lang lang);
/* "1 Gb/s", "100 Mb/s", "2.5 Gb/s"; "" when unknown */
void format_link(char *buf, size_t len, int mbps);
/* Wi-Fi bars, 1 to 4, from the signal level in dBm; 0 when unknown */
int signal_bars(int dbm);
/* Wi-Fi bars, 1 to 4, from the signal in percent (scan results) */
int signal_bars_percent(int percent);
/* A password the network's security accepts: 8 to 63 printable ASCII for WPA, none when open. */
bool wifi_password_ok(enum wifi_sec sec, const char *password);
/* The end of text that fits in max characters (UTF-8 aware): "…" and the last max - 1. */
void tail_copy(char *dst, size_t len, const char *text, int max);
/* "en", "pt" */
const char *lang_code(enum lang lang);
/* Language from its code; false when unknown. */
bool lang_parse(const char *code, enum lang *lang);
/* A clock before 2025 was not set by the network yet. */
bool clock_is_set(time_t now);
