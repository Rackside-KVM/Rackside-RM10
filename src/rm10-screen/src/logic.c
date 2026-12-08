#include "logic.h"

#include <ctype.h>
#include <stdio.h>
#include <string.h>

void touch_to_screen(int tx, int ty, int max_x, int max_y, int *x, int *y)
{
	if (tx < 0)
		tx = 0;
	if (ty < 0)
		ty = 0;
	if (tx > max_x)
		tx = max_x;
	if (ty > max_y)
		ty = max_y;
	/* The panel's long side runs bottom to top on the screen; its short side runs top to bottom. */
	*x = (SCREEN_W - 1) - ty * (SCREEN_W - 1) / max_y;
	*y = tx * (SCREEN_H - 1) / max_x;
}

size_t screen_to_fb(int x, int y, size_t stride)
{
	int fx = y;
	int fy = (PANEL_H - 1) - x;

	return (size_t)fy * stride + (size_t)fx * 4;
}

static const char *const days[LANG_COUNT][7] = {
	{ "SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT" },
	{ "DOM", "SEG", "TER", "QUA", "QUI", "SEX", "SÁB" },
};
static const char *const months[LANG_COUNT][12] = {
	{ "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC" },
	{ "JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ" },
};

void format_date(char *buf, size_t len, const struct tm *tm, enum lang lang)
{
	snprintf(buf, len, "%s %02d %s", days[lang][tm->tm_wday % 7], tm->tm_mday, months[lang][tm->tm_mon % 12]);
}

void format_time(char *buf, size_t len, const struct tm *tm)
{
	snprintf(buf, len, "%02d:%02d", tm->tm_hour, tm->tm_min);
}

void format_uptime(char *buf, size_t len, long seconds, enum lang lang)
{
	long days_up = seconds / 86400, hours = seconds % 86400 / 3600, minutes = seconds % 3600 / 60;
	static const char *const day[LANG_COUNT][2] = { { "day", "days" }, { "dia", "dias" } };

	if (days_up > 0)
		snprintf(buf, len, "%ld %s %ld h", days_up, day[lang][days_up != 1], hours);
	else if (hours > 0)
		snprintf(buf, len, "%ld h %ld min", hours, minutes);
	else
		snprintf(buf, len, "%ld min", minutes);
}

void format_uptime_short(char *buf, size_t len, long seconds)
{
	long days_up = seconds / 86400, hours = seconds % 86400 / 3600, minutes = seconds % 3600 / 60;

	if (days_up > 0)
		snprintf(buf, len, "%ld d %ld h", days_up, hours);
	else if (hours > 0)
		snprintf(buf, len, "%ld h %ld min", hours, minutes);
	else
		snprintf(buf, len, "%ld min", minutes);
}

void upper_copy(char *dst, size_t len, const char *src)
{
	size_t i;

	if (!len)
		return;
	for (i = 0; i + 1 < len && src[i]; i++)
		dst[i] = (char)toupper((unsigned char)src[i]);
	dst[i] = '\0';
}

void format_hdmi(char *buf, size_t len, const struct state *st, enum lang lang)
{
	if (st->hdmi_signal && st->hdmi_width > 0 && st->hdmi_height > 0)
		snprintf(buf, len, "HDMI %d×%d", st->hdmi_width, st->hdmi_height);
	else
		snprintf(buf, len, "%s", lang == LANG_PT ? "SEM SINAL" : "NO SIGNAL");
}

void format_link(char *buf, size_t len, int mbps)
{
	if (mbps <= 0)
		snprintf(buf, len, "%s", "");
	else if (mbps < 1000)
		snprintf(buf, len, "%d Mb/s", mbps);
	else if (mbps % 1000)
		snprintf(buf, len, "%d.%d Gb/s", mbps / 1000, mbps % 1000 / 100);
	else
		snprintf(buf, len, "%d Gb/s", mbps / 1000);
}

int signal_bars(int dbm)
{
	if (dbm >= 0)
		return 0;
	if (dbm >= -55)
		return 4;
	if (dbm >= -65)
		return 3;
	if (dbm >= -75)
		return 2;
	return 1;
}

int signal_bars_percent(int percent)
{
	if (percent > 75)
		return 4;
	if (percent > 50)
		return 3;
	if (percent > 25)
		return 2;
	return 1;
}

bool wifi_password_ok(enum wifi_sec sec, const char *password)
{
	size_t n = strlen(password), i;

	if (sec == SEC_OPEN)
		return n == 0;
	if (sec == SEC_OTHER || n < 8 || n > 63)
		return false;
	for (i = 0; i < n; i++)
		if ((unsigned char)password[i] < 0x20 || (unsigned char)password[i] > 0x7e)
			return false;
	return true;
}

void tail_copy(char *dst, size_t len, const char *text, int max)
{
	const char *p = text + strlen(text);
	int chars = 0;

	/* Walk back over UTF-8 characters until max - 1 fit. */
	while (p > text) {
		const char *q = p - 1;

		while (q > text && ((unsigned char)*q & 0xC0) == 0x80)
			q--;
		if (chars + 1 > max - 1 && q > text)
			break;
		p = q;
		chars++;
	}
	if (p == text)
		snprintf(dst, len, "%s", text);
	else
		snprintf(dst, len, "…%s", p);
}

static const char *const lang_codes[LANG_COUNT] = { "en", "pt" };

const char *lang_code(enum lang lang)
{
	return lang_codes[lang];
}

bool lang_parse(const char *code, enum lang *lang)
{
	int i;

	for (i = 0; i < LANG_COUNT; i++)
		if (!strcmp(code, lang_codes[i])) {
			*lang = (enum lang)i;
			return true;
		}
	return false;
}

bool clock_is_set(time_t now)
{
	return now >= 1735689600; /* 2025-01-01 */
}
