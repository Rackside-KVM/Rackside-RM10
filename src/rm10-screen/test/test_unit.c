/* Tests of the pure functions: touch and pixel mapping, text formats. */
#include <stdio.h>
#include <string.h>

#include "logic.h"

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

	format_date(buf, sizeof(buf), &tm);
	CHECK_STR(buf, "MON 07 DEC 2026");
	format_time(buf, sizeof(buf), &tm);
	CHECK_STR(buf, "07:05");
	format_uptime(buf, sizeof(buf), 3 * 86400 + 4 * 3600 + 59);
	CHECK_STR(buf, "3 days 4 h");
	format_uptime(buf, sizeof(buf), 86400);
	CHECK_STR(buf, "1 day 0 h");
	format_uptime(buf, sizeof(buf), 5 * 3600 + 12 * 60);
	CHECK_STR(buf, "5 h 12 min");
	format_uptime(buf, sizeof(buf), 59);
	CHECK_STR(buf, "0 min");
	format_hdmi(buf, sizeof(buf), &st);
	CHECK_STR(buf, "HDMI 3840×2160");
	st.hdmi_signal = false;
	format_hdmi(buf, sizeof(buf), &st);
	CHECK_STR(buf, "NO SIGNAL");
	format_watching(buf, sizeof(buf), 2);
	CHECK_STR(buf, "2 WATCHING");
	format_watching(buf, sizeof(buf), -1);
	CHECK_STR(buf, "");
	upper_copy(buf, 5, "example");
	CHECK_STR(buf, "EXAM");
	CHECK(!clock_is_set(0));
	CHECK(clock_is_set(1796688000));
}

int main(void)
{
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
