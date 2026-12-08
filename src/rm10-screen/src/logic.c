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

int signal_percent(int dbm)
{
	if (dbm >= 0)
		return 0;
	if (dbm <= -100)
		return 0;
	if (dbm >= -50)
		return 100;
	return 2 * (dbm + 100);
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

int refresh_hz(unsigned long long pixelclock, int total_w, int total_h)
{
	unsigned long long frame = (unsigned long long)total_w * (unsigned long long)total_h;

	if (!pixelclock || total_w <= 0 || total_h <= 0)
		return 0;
	return (int)((pixelclock + frame / 2) / frame);
}

bool hdmi_out_open(int mode, bool watched)
{
	return mode == 0 || (mode == 3 && !watched);
}

int jpeg_scale_denom(int w, int h, int min_w, int min_h)
{
	int d;

	for (d = 8; d > 1; d /= 2)
		if (w / d >= min_w && h / d >= min_h)
			return d;
	return 1;
}

void fit_inside(int src_w, int src_h, int dst_w, int dst_h, int *x, int *y, int *w, int *h)
{
	if (src_w <= 0 || src_h <= 0) {
		*x = *y = 0;
		*w = dst_w;
		*h = dst_h;
		return;
	}
	if ((long long)src_w * dst_h >= (long long)src_h * dst_w) {
		*w = dst_w;
		*h = (int)((long long)src_h * dst_w / src_w);
	} else {
		*h = dst_h;
		*w = (int)((long long)src_w * dst_h / src_h);
	}
	*x = (dst_w - *w) / 2;
	*y = (dst_h - *h) / 2;
}

#define WS_MAX_PAYLOAD (1u << 20)

size_t ws_frame_parse(const unsigned char *buf, size_t len, int *opcode, size_t *payload_off, size_t *payload_len)
{
	size_t off = 2, n;
	int i;

	if (len < 2)
		return 0;
	if (buf[1] & 0x80)          /* a server never masks */
		return WS_BAD;
	n = buf[1] & 0x7f;
	if (n == 126) {
		if (len < 4)
			return 0;
		n = (size_t)buf[2] << 8 | buf[3];
		off = 4;
	} else if (n == 127) {
		if (len < 10)
			return 0;
		for (n = 0, i = 2; i < 10; i++) {
			if (n > WS_MAX_PAYLOAD)
				return WS_BAD;
			n = n << 8 | buf[i];
		}
		off = 10;
	}
	if (n > WS_MAX_PAYLOAD)
		return WS_BAD;
	if (len < off + n)
		return 0;
	*opcode = buf[0] & 0x0f;
	*payload_off = off;
	*payload_len = n;
	return off + n;
}

size_t ws_frame_make(unsigned char *out, int opcode, const unsigned char *payload, size_t len, const unsigned char mask[4])
{
	size_t i;

	if (len > 125)
		len = 125;
	out[0] = (unsigned char)(0x80 | (opcode & 0x0f));
	out[1] = (unsigned char)(0x80 | len);
	memcpy(out + 2, mask, 4);
	for (i = 0; i < len; i++)
		out[6 + i] = payload[i] ^ mask[i % 4];
	return 6 + len;
}

bool credit_parse(char *line, struct credit *out)
{
	char *field[4], *p = line;
	int i;

	line[strcspn(line, "\r\n")] = '\0';
	for (i = 0; i < 4; i++) {
		field[i] = p;
		p = strchr(p, '\t');
		if (i < 3) {
			if (!p)
				return false;
			*p++ = '\0';
		}
	}
	if (!field[1][0])
		return false;
	out->main = field[0][0] == '1';
	out->name = field[1];
	out->version = field[2];
	out->license = field[3];
	return true;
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
