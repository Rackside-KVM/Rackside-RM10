/* Tests of the pure functions: touch and pixel mapping, text formats. */
#include <stdio.h>
#include <string.h>

#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

#include "i18n.h"
#include "logic.h"
#include "settings.h"

static int failures;

#define CHECK(cond)                                                              \
	do {                                                                     \
		if (!(cond)) {                                                   \
			fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #cond); \
			failures++;                                              \
		}                                                                \
	} while (0)

#define CHECK_STR(got, want) CHECK(strcmp((got), (want)) == 0)

static void test_touch(void)
{
	int x, y;

	/* Panel origin (top of the standing panel, left edge) is the screen's top right corner. */
	touch_to_screen(0, 0, 180, 454, &x, &y);
	CHECK(x == SCREEN_W - 1 && y == 0);
	/* Far end of the long side is the screen's left edge. */
	touch_to_screen(180, 454, 180, 454, &x, &y);
	CHECK(x == 0 && y == SCREEN_H - 1);
	/* Out of range values stay on the screen. */
	touch_to_screen(-5, 999, 180, 454, &x, &y);
	CHECK(x == 0 && y == 0);
}

static void test_fb(void)
{
	/* Screen top left is the panel's bottom left: the boot pictures read bottom to top. */
	CHECK(screen_to_fb(0, 0, 720) == (size_t)(PANEL_H - 1) * 720);
	/* Screen top right is the panel's top left. */
	CHECK(screen_to_fb(SCREEN_W - 1, 0, 720) == 0);
	/* Screen bottom left is the panel's bottom right. */
	CHECK(screen_to_fb(0, SCREEN_H - 1, 720) == (size_t)(PANEL_H - 1) * 720 + (PANEL_W - 1) * 4);
}

static void test_formats(void)
{
	struct tm tm = { .tm_year = 126, .tm_mon = 11, .tm_mday = 7, .tm_wday = 1, .tm_hour = 7, .tm_min = 5 };
	struct state st = { .hdmi_signal = true, .hdmi_width = 3840, .hdmi_height = 2160 };
	char buf[64];

	format_date(buf, sizeof(buf), &tm, LANG_EN);
	CHECK_STR(buf, "MON 07 DEC");
	format_date(buf, sizeof(buf), &tm, LANG_PT);
	CHECK_STR(buf, "SEG 07 DEZ");
	format_time(buf, sizeof(buf), &tm);
	CHECK_STR(buf, "07:05");
	format_uptime(buf, sizeof(buf), 3 * 86400 + 4 * 3600 + 59, LANG_EN);
	CHECK_STR(buf, "3 days 4 h");
	format_uptime(buf, sizeof(buf), 3 * 86400 + 4 * 3600 + 59, LANG_PT);
	CHECK_STR(buf, "3 dias 4 h");
	format_uptime(buf, sizeof(buf), 86400, LANG_EN);
	CHECK_STR(buf, "1 day 0 h");
	format_uptime(buf, sizeof(buf), 5 * 3600 + 12 * 60, LANG_EN);
	CHECK_STR(buf, "5 h 12 min");
	format_uptime(buf, sizeof(buf), 59, LANG_EN);
	CHECK_STR(buf, "0 min");
	format_uptime_short(buf, sizeof(buf), 3 * 86400 + 4 * 3600 + 59);
	CHECK_STR(buf, "3 d 4 h");
	format_uptime_short(buf, sizeof(buf), 5 * 3600 + 12 * 60);
	CHECK_STR(buf, "5 h 12 min");
	format_hdmi(buf, sizeof(buf), &st, LANG_PT);
	CHECK_STR(buf, "HDMI 3840×2160");
	st.hdmi_signal = false;
	format_hdmi(buf, sizeof(buf), &st, LANG_EN);
	CHECK_STR(buf, "NO SIGNAL");
	format_hdmi(buf, sizeof(buf), &st, LANG_PT);
	CHECK_STR(buf, "SEM SINAL");
	format_link(buf, sizeof(buf), 1000);
	CHECK_STR(buf, "1 Gb/s");
	format_link(buf, sizeof(buf), 100);
	CHECK_STR(buf, "100 Mb/s");
	format_link(buf, sizeof(buf), 2500);
	CHECK_STR(buf, "2.5 Gb/s");
	format_link(buf, sizeof(buf), -1);
	CHECK_STR(buf, "");
	CHECK(signal_bars(-27) == 4 && signal_bars(-60) == 3 && signal_bars(-70) == 2 && signal_bars(-90) == 1);
	CHECK(signal_bars(0) == 0);
	{
		char good[] = "1\tLinux\t6.1.172\tGPL-2.0\n", rest[] = "0\tzlib\t\tZlib", bad[] = "1\tLinux";
		struct credit c;

		CHECK(credit_parse(good, &c) && c.main);
		CHECK_STR(c.name, "Linux");
		CHECK_STR(c.version, "6.1.172");
		CHECK_STR(c.license, "GPL-2.0");
		CHECK(credit_parse(rest, &c) && !c.main && !c.version[0]);
		CHECK(!credit_parse(bad, &c));
	}
	{
		char h[65], big[200];

		sha256_hex("", 0, h);
		CHECK_STR(h, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
		sha256_hex("abc", 3, h);
		CHECK_STR(h, "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
		/* 56 bytes: the padding takes a second block */
		sha256_hex("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq", 56, h);
		CHECK_STR(h, "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
		memset(big, 'a', sizeof(big));
		sha256_hex(big, sizeof(big), h);
		CHECK_STR(h, "c2a908d98f5df987ade41b5fce213067efbcc21ef2240212a41e54b5e7c28ae5");
		CHECK(pin_valid("0123") && !pin_valid("012") && !pin_valid("01234") && !pin_valid("12a4"));
		pin_hash("00ff", "1234", h);
		sha256_hex("00ff:1234", 9, big);
		CHECK_STR(h, big);
	}
	CHECK(signal_percent(-41) == 100);
	CHECK(signal_percent(-59) == 82);
	CHECK(signal_percent(-100) == 0 && signal_percent(-120) == 0 && signal_percent(0) == 0);
	CHECK(refresh_hz(148500000ULL, 2200, 1125) == 60);
	CHECK(refresh_hz(594000000ULL, 4400, 2250) == 60);
	CHECK(refresh_hz(0, 2200, 1125) == 0 && refresh_hz(148500000ULL, 0, 1125) == 0);
	CHECK(hdmi_out_open(0, true) && !hdmi_out_open(2, false) && hdmi_out_open(3, false) && !hdmi_out_open(3, true));
	CHECK(jpeg_scale_denom(3840, 2160, 320, 180) == 8);
	CHECK(jpeg_scale_denom(1920, 1080, 320, 180) == 4);
	CHECK(jpeg_scale_denom(640, 480, 320, 180) == 2);
	CHECK(jpeg_scale_denom(320, 180, 320, 180) == 1);
	{
		int x, y, w, h;

		fit_inside(3840, 2160, 320, 180, &x, &y, &w, &h);
		CHECK(x == 0 && y == 0 && w == 320 && h == 180);
		fit_inside(640, 480, 320, 180, &x, &y, &w, &h);
		CHECK(w == 240 && h == 180 && x == 40 && y == 0);
		fit_inside(1920, 600, 320, 180, &x, &y, &w, &h);
		CHECK(w == 320 && h == 100 && x == 0 && y == 40);
	}
	{
		static const unsigned char ping[] = { 0x89, 0x02, 'h', 'i' };
		static const unsigned char mid[] = { 0x81, 126, 0x01, 0x00 };
		static const unsigned char masked[] = { 0x81, 0x81, 1, 2, 3, 4, 'x' };
		static const unsigned char huge[] = { 0x82, 127, 0, 0, 0, 1, 0, 0, 0, 0 };
		unsigned char out[16];
		int op;
		size_t off, n;

		CHECK(ws_frame_parse(ping, 1, &op, &off, &n) == 0);
		CHECK(ws_frame_parse(ping, 3, &op, &off, &n) == 0);
		CHECK(ws_frame_parse(ping, 4, &op, &off, &n) == 4 && op == WS_PING && off == 2 && n == 2);
		CHECK(ws_frame_parse(mid, 4, &op, &off, &n) == 0);
		CHECK(ws_frame_parse(masked, 7, &op, &off, &n) == WS_BAD);
		CHECK(ws_frame_parse(huge, 10, &op, &off, &n) == WS_BAD);
		CHECK(ws_frame_make(out, WS_PONG, (const unsigned char *)"hi", 2, (const unsigned char *)"\x01\x02\x03\x04") == 8);
		CHECK(out[0] == 0x8A && out[1] == 0x82 && out[6] == ('h' ^ 1) && out[7] == ('i' ^ 2));
	}
	CHECK(signal_bars_percent(82) == 4 && signal_bars_percent(55) == 3 && signal_bars_percent(40) == 2);
	CHECK(signal_bars_percent(10) == 1);
	CHECK(wifi_password_ok(SEC_OPEN, ""));
	CHECK(!wifi_password_ok(SEC_OPEN, "x"));
	CHECK(!wifi_password_ok(SEC_PSK, "1234567"));
	CHECK(wifi_password_ok(SEC_PSK, "12345678"));
	CHECK(wifi_password_ok(SEC_SAE, "a b~c{d}e"));
	CHECK(!wifi_password_ok(SEC_PSK, "senha\x7fmuito"));
	CHECK(!wifi_password_ok(SEC_PSK, "çãoçãoçã"));
	CHECK(!wifi_password_ok(SEC_OTHER, "12345678"));
	tail_copy(buf, sizeof(buf), "short", 18);
	CHECK_STR(buf, "short");
	tail_copy(buf, sizeof(buf), "abcdefghij", 5);
	CHECK_STR(buf, "…ghij");
	tail_copy(buf, sizeof(buf), "••••••", 4);
	CHECK_STR(buf, "…•••");
	{
		enum lang lang = LANG_EN;

		CHECK(lang_parse("pt", &lang) && lang == LANG_PT);
		CHECK(!lang_parse("xx", &lang) && lang == LANG_PT);
		CHECK_STR(lang_code(LANG_EN), "en");
	}
	upper_copy(buf, 5, "example");
	CHECK_STR(buf, "EXAM");
	CHECK(!clock_is_set(0));
	CHECK(clock_is_set(1796688000));
}

/* The printf conversions of a text, in order ("%d%s"); "%%" is not one. */
static void conversions(const char *t, char *out, size_t size)
{
	size_t n = 0;

	for (; *t; t++) {
		if (*t != '%')
			continue;
		if (t[1] == '%') {
			t++;
			continue;
		}
		while (*++t && !strchr("diouxXcspfgeEG", *t))
			if (n + 1 < size)
				out[n++] = *t;
		if (*t && n + 1 < size)
			out[n++] = *t;
		if (!*t)
			break;
	}
	out[n] = '\0';
}

/* Every text has both languages, with the same printf conversions (a wrong one is undefined behaviour). */
static void test_texts(void)
{
	char en[32], other[32];
	int id, lang;

	for (lang = 0; lang < LANG_COUNT; lang++) {
		i18n_set((enum lang)lang);
		for (id = 0; id < T_COUNT; id++)
			CHECK(tx((enum text)id) && tx((enum text)id)[0]);
	}
	for (id = 0; id < T_COUNT; id++) {
		i18n_set(LANG_EN);
		conversions(tx((enum text)id), en, sizeof(en));
		for (lang = 0; lang < LANG_COUNT; lang++) {
			i18n_set((enum lang)lang);
			conversions(tx((enum text)id), other, sizeof(other));
			if (strcmp(en, other))
				fprintf(stderr, "text %d: \"%s\" against \"%s\"\n", id, en, other);
			CHECK(!strcmp(en, other));
		}
	}
	i18n_set(LANG_EN);
}

static void test_settings(void)
{
	char path[] = "/tmp/rm10-screen-test-XXXXXX";
	struct settings s = { .lang = LANG_PT, .brightness = 35, .sleep_s = 0 };
	int fd = mkstemp(path);
	FILE *f;

	CHECK(fd >= 0);
	close(fd);
	CHECK(settings_save(path, &s));
	s.lang = LANG_EN;
	s.brightness = 1;
	s.sleep_s = 1;
	settings_load(path, &s);
	CHECK(s.lang == LANG_PT && s.brightness == 35 && s.sleep_s == 0);
	/* Values out of range, or a sleep time the screen does not offer, get the defaults. */
	f = fopen(path, "w");
	CHECK(f != NULL);
	fputs("brightness=2\nsleep=45\n", f);
	fclose(f);
	settings_load(path, &s);
	CHECK(s.brightness == BRIGHTNESS_DEFAULT && s.sleep_s == SLEEP_DEFAULT);
	f = fopen(path, "w");
	fputs("brightness=70x\nsleep=300\n", f);
	fclose(f);
	settings_load(path, &s);
	CHECK(s.brightness == BRIGHTNESS_DEFAULT && s.sleep_s == 300);
	/* The PIN: kept as salt and hash, checked, cleared; a broken line is no PIN. */
	CHECK(!settings_set_pin(&s, "12"));
	CHECK(settings_set_pin(&s, "4821") && settings_has_pin(&s) && !strstr(s.pin, "4821"));
	CHECK(settings_save(path, &s));
	{
		struct stat sb;

		CHECK(stat(path, &sb) == 0 && (sb.st_mode & 0777) == 0600);
	}
	settings_load(path, &s);
	CHECK(settings_pin_ok(&s, "4821") && !settings_pin_ok(&s, "4822") && !settings_pin_ok(&s, "482"));
	{
		struct settings t = s;

		CHECK(settings_set_pin(&t, "4821") && strcmp(t.pin, s.pin) != 0);  /* a new salt each time */
		t.pin[5] = 'z';
		CHECK(!settings_has_pin(&t) && !settings_pin_ok(&t, "4821"));
	}
	CHECK(settings_set_pin(&s, NULL) && !settings_has_pin(&s));
	unlink(path);
	/* A missing file gives the defaults. */
	settings_load(path, &s);
	CHECK(s.lang == LANG_EN && s.brightness == BRIGHTNESS_DEFAULT && s.sleep_s == SLEEP_DEFAULT && !s.pin[0]);
}

static void test_blank(void)
{
	static uint32_t px[32 * 18];
	struct blank b = { 0 };
	int mean, peak, i;

	/* Three black samples in a row; a bright one undoes it at once. */
	CHECK(!blank_sample(&b, 16, 30));
	CHECK(!blank_sample(&b, 16, 30));
	CHECK(blank_sample(&b, 16, 30));
	CHECK(blank_sample(&b, 0, 0));
	CHECK(!blank_sample(&b, 16, 200));   /* a cursor on black */
	CHECK(!blank_sample(&b, 10, 10));
	/* Luma: black, then one white pixel on the grid. */
	for (i = 0; i < 32 * 18; i++)
		px[i] = 0xFF101010;
	picture_luma(px, 32, 18, 4, &mean, &peak);
	CHECK(mean == 16 && peak == 16);
	px[2 * 32 + 2] = 0xFFFFFFFF;
	picture_luma(px, 32, 18, 4, &mean, &peak);
	CHECK(peak == 255 && mean == (31 * 16 + 255) / 32);   /* 4 x 8 samples */
}

static void test_wifi_qr(void)
{
	char buf[128];

	wifi_qr_text(buf, sizeof(buf), "RACKSIDE-3C5A", "k7m2-q9xf-h3pd");
	CHECK_STR(buf, "WIFI:T:WPA;S:RACKSIDE-3C5A;P:k7m2-q9xf-h3pd;;");
	wifi_qr_text(buf, sizeof(buf), "a;b:c", "p\"w\\,");
	CHECK_STR(buf, "WIFI:T:WPA;S:a\\;b\\:c;P:p\\\"w\\\\\\,;;");
	wifi_qr_text(buf, 20, "RACKSIDE-3C5A", "k7m2-q9xf-h3pd");
	CHECK(strlen(buf) < 20);
}

static void test_zones(void)
{
	char buf[64];

	format_utc_offset(buf, sizeof(buf), 0);
	CHECK_STR(buf, "UTC");
	format_utc_offset(buf, sizeof(buf), -180);
	CHECK_STR(buf, "UTC\u22123");
	format_utc_offset(buf, sizeof(buf), 330);
	CHECK_STR(buf, "UTC+5:30");
	format_utc_offset(buf, sizeof(buf), -570);
	CHECK_STR(buf, "UTC\u22129:30");
	format_zone(buf, sizeof(buf), "America/Sao_Paulo", 0);
	CHECK_STR(buf, "America/Sao Paulo");
	format_zone(buf, sizeof(buf), "America/Sao_Paulo", 1);
	CHECK_STR(buf, "Sao Paulo");
	format_zone(buf, sizeof(buf), "America/Argentina/Buenos_Aires", 1);
	CHECK_STR(buf, "Argentina/Buenos Aires");
	format_zone(buf, sizeof(buf), "UTC", 1);
	CHECK_STR(buf, "UTC");
	format_zone(buf, 6, "America/Sao_Paulo", 1);
	CHECK_STR(buf, "Sao P");
}

static void test_update_status(void)
{
	struct update_view u = { 0 };

	CHECK(update_status(&u) == UPS_UNKNOWN);
	CHECK(!update_busy(&u));
	u.known = true;
	strcpy(u.job, "idle");
	strcpy(u.current, "0.2.0");
	CHECK(update_status(&u) == UPS_CURRENT);
	CHECK(!update_pending(&u));
	CHECK(!update_busy(&u));
	strcpy(u.available, "0.3.0");
	CHECK(update_status(&u) == UPS_NO_IMAGE);   /* a tag with no image yet: nothing to install */
	CHECK(!update_pending(&u));
	u.avail_image = true;
	CHECK(update_status(&u) == UPS_AVAILABLE);
	CHECK(update_pending(&u));
	u.checking = true;
	CHECK(update_status(&u) == UPS_CHECKING);
	CHECK(update_busy(&u));
	u.checking = false;
	u.check_failed = u.needs_token = true;
	CHECK(update_status(&u) == UPS_TOKEN);       /* the reason that has a fix comes first */
	u.needs_token = false;
	CHECK(update_status(&u) == UPS_CHECK_FAILED);
	/* What is happening wins over the last check. */
	strcpy(u.job, "downloading");
	CHECK(update_status(&u) == UPS_DOWNLOADING);
	CHECK(update_busy(&u));
	strcpy(u.job, "verifying");
	CHECK(update_status(&u) == UPS_VERIFYING);
	CHECK(update_busy(&u));
	strcpy(u.job, "ready");
	u.job_release = true;
	CHECK(update_status(&u) == UPS_UNSIGNED);
	u.job_release = false;                       /* a file sent on the web is not the screen's to install */
	CHECK(update_status(&u) == UPS_CHECK_FAILED);
	strcpy(u.job, "installing");
	CHECK(update_status(&u) == UPS_RESTARTING);
	CHECK(update_busy(&u));
	strcpy(u.job, "restarting");
	CHECK(update_status(&u) == UPS_RESTARTING);
	strcpy(u.job, "installed");
	CHECK(update_status(&u) == UPS_INSTALLED);
	CHECK(!update_busy(&u));
	strcpy(u.job, "error");
	CHECK(update_status(&u) == UPS_FAILED);
}

int main(void)
{
	test_wifi_qr();
	test_zones();
	test_blank();
	test_texts();
	test_settings();
	test_touch();
	test_fb();
	test_formats();
	test_update_status();
	if (failures) {
		fprintf(stderr, "%d failed\n", failures);
		return 1;
	}
	printf("ok\n");
	return 0;
}
