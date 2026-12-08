/* Tests of the pure functions: touch and pixel mapping, text formats. */
#include <stdio.h>
#include <string.h>

#include <stdlib.h>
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

/* Every text has both languages. */
static void test_texts(void)
{
	int id, lang;

	for (lang = 0; lang < LANG_COUNT; lang++) {
		i18n_set((enum lang)lang);
		for (id = 0; id < T_COUNT; id++)
			CHECK(tx((enum text)id) && tx((enum text)id)[0]);
	}
	i18n_set(LANG_EN);
}

static void test_settings(void)
{
	char path[] = "/tmp/rm10-screen-test-XXXXXX";
	struct settings s = { .lang = LANG_PT };
	int fd = mkstemp(path);

	CHECK(fd >= 0);
	close(fd);
	CHECK(settings_save(path, &s));
	s.lang = LANG_EN;
	settings_load(path, &s);
	CHECK(s.lang == LANG_PT);
	unlink(path);
	/* A missing file gives the defaults. */
	settings_load(path, &s);
	CHECK(s.lang == LANG_EN);
}

int main(void)
{
	test_texts();
	test_settings();
	test_touch();
	test_fb();
	test_formats();
	if (failures) {
		fprintf(stderr, "%d failed\n", failures);
		return 1;
	}
	printf("ok\n");
	return 0;
}
