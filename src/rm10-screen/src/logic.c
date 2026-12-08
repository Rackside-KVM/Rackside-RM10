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

static const char *const days[] = { "SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT" };
static const char *const months[] = { "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
				       "JUL", "AUG", "SEP", "OCT", "NOV", "DEC" };

void format_date(char *buf, size_t len, const struct tm *tm)
{
	snprintf(buf, len, "%s %02d %s %04d", days[tm->tm_wday % 7], tm->tm_mday,
		 months[tm->tm_mon % 12], tm->tm_year + 1900);
}

void format_time(char *buf, size_t len, const struct tm *tm)
{
	snprintf(buf, len, "%02d:%02d", tm->tm_hour, tm->tm_min);
}

void format_uptime(char *buf, size_t len, long seconds)
{
	long days_up = seconds / 86400, hours = seconds % 86400 / 3600, minutes = seconds % 3600 / 60;

	if (days_up > 0)
		snprintf(buf, len, "%ld %s %ld h", days_up, days_up == 1 ? "day" : "days", hours);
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

void format_hdmi(char *buf, size_t len, const struct state *st)
{
	if (st->hdmi_signal && st->hdmi_width > 0 && st->hdmi_height > 0)
		snprintf(buf, len, "HDMI %d×%d", st->hdmi_width, st->hdmi_height);
	else
		snprintf(buf, len, "NO SIGNAL");
}

void format_watching(char *buf, size_t len, int watching)
{
	if (watching < 0)
		snprintf(buf, len, "%s", "");
	else
		snprintf(buf, len, "%d WATCHING", watching);
}

bool clock_is_set(time_t now)
{
	return now >= 1735689600; /* 2025-01-01 */
}
