#include "settings.h"

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define SALT_BYTES 8

const int settings_sleep_choices[4] = { 30, 60, 300, 0 };

bool settings_sleep_valid(int s)
{
	int i;

	for (i = 0; i < 4; i++)
		if (settings_sleep_choices[i] == s)
			return true;
	return false;
}

/* A whole decimal number in [lo, hi], or fallback. */
static int number(const char *v, int lo, int hi, int fallback)
{
	char *end;
	long n = strtol(v, &end, 10);

	return *v && !*end && n >= lo && n <= hi ? (int)n : fallback;
}

void settings_load(const char *path, struct settings *s)
{
	FILE *f = fopen(path, "r");
	char line[128];

	s->lang = LANG_EN;
	s->brightness = BRIGHTNESS_DEFAULT;
	s->sleep_s = SLEEP_DEFAULT;
	s->pin[0] = '\0';
	if (!f)
		return;
	while (fgets(line, sizeof(line), f)) {
		char *v = strchr(line, '=');

		if (!v)
			continue;
		*v++ = '\0';
		v[strcspn(v, "\r\n")] = '\0';
		if (!strcmp(line, "lang"))
			lang_parse(v, &s->lang);
		else if (!strcmp(line, "brightness"))
			s->brightness = number(v, BRIGHTNESS_MIN, 100, BRIGHTNESS_DEFAULT);
		else if (!strcmp(line, "sleep")) {
			s->sleep_s = number(v, 0, 3600, SLEEP_DEFAULT);
			if (!settings_sleep_valid(s->sleep_s))
				s->sleep_s = SLEEP_DEFAULT;
		} else if (!strcmp(line, "pin"))
			snprintf(s->pin, sizeof(s->pin), "%s", v);
	}
	fclose(f);
}

bool settings_save(const char *path, const struct settings *s)
{
	char tmp[512];
	FILE *f;
	bool ok;

	snprintf(tmp, sizeof(tmp), "%s.new", path);
	int fd;

	/* Only the screen's user reads it: it holds the PIN's hash. */
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
	if (fd < 0)
		return false;
	fchmod(fd, 0600);
	f = fdopen(fd, "w");
	if (!f) {
		close(fd);
		return false;
	}
	fprintf(f, "lang=%s\nbrightness=%d\nsleep=%d\n", lang_code(s->lang), s->brightness, s->sleep_s);
	if (settings_has_pin(s))
		fprintf(f, "pin=%s\n", s->pin);
	ok = fflush(f) == 0;
	ok = fclose(f) == 0 && ok;
	return ok && rename(tmp, path) == 0;
}

/* "salt:hash": SALT_BYTES * 2 hex digits, a colon, 64 hex digits. */
bool settings_has_pin(const struct settings *s)
{
	size_t i;

	if (strlen(s->pin) != SALT_BYTES * 2 + 1 + 64 || s->pin[SALT_BYTES * 2] != ':')
		return false;
	for (i = 0; s->pin[i]; i++)
		if (i != SALT_BYTES * 2 && !strchr("0123456789abcdef", s->pin[i]))
			return false;
	return true;
}

bool settings_set_pin(struct settings *s, const char *pin)
{
	unsigned char raw[SALT_BYTES];
	char salt[SALT_BYTES * 2 + 1], hash[65];
	int fd, i;
	bool ok;

	if (!pin) {
		s->pin[0] = '\0';
		return true;
	}
	if (!pin_valid(pin))
		return false;
	fd = open("/dev/urandom", O_RDONLY | O_CLOEXEC);
	ok = fd >= 0 && read(fd, raw, sizeof(raw)) == (ssize_t)sizeof(raw);
	if (fd >= 0)
		close(fd);
	if (!ok)
		return false;
	for (i = 0; i < SALT_BYTES; i++)
		snprintf(salt + 2 * i, 3, "%02x", raw[i]);
	pin_hash(salt, pin, hash);
	snprintf(s->pin, sizeof(s->pin), "%s:%s", salt, hash);
	return true;
}

bool settings_pin_ok(const struct settings *s, const char *pin)
{
	char salt[SALT_BYTES * 2 + 1], hash[65];
	unsigned char diff = 0;
	int i;

	if (!settings_has_pin(s) || !pin_valid(pin))
		return false;
	memcpy(salt, s->pin, SALT_BYTES * 2);
	salt[SALT_BYTES * 2] = '\0';
	pin_hash(salt, pin, hash);
	for (i = 0; i < 64; i++)
		diff |= (unsigned char)(hash[i] ^ s->pin[SALT_BYTES * 2 + 1 + i]);
	return diff == 0;
}

bool settings_changed(const char *path)
{
	/* Saving replaces the file, so a new inode tells a change even within the same second. */
	static struct { long long mtime, ino, size; bool seen; } last;
	struct stat st;
	long long mtime = 0, ino = 0, size = -1;

	if (!stat(path, &st)) {
		mtime = (long long)st.st_mtime;
		ino = (long long)st.st_ino;
		size = (long long)st.st_size;
	}
	if (last.seen && mtime == last.mtime && ino == last.ino && size == last.size)
		return false;
	last.mtime = mtime;
	last.ino = ino;
	last.size = size;
	last.seen = true;
	return true;
}

unsigned lockout_wait_ms(int n)
{
	unsigned ms;

	if (n < 0)
		n = 0;
	ms = n >= 5 ? LOCKOUT_WAIT_MAX_MS : (unsigned)LOCKOUT_WAIT_MS << n;
	return ms > LOCKOUT_WAIT_MAX_MS ? LOCKOUT_WAIT_MAX_MS : ms;
}

/* A decimal number, kept within [0, hi] (saturating, so a big value is not a way to a small one); 0 when it is
 * not a number. */
static int saturated(const char *v, int hi)
{
	char *end;
	long n = strtol(v, &end, 10);

	if (!*v || *end)
		return 0;
	return n < 0 ? 0 : n > hi ? hi : (int)n;
}

void lockout_load(const char *path, struct lockout *l)
{
	FILE *f = fopen(path, "r");
	char line[64];

	l->wrong = 0;
	l->waits = 0;
	l->pending = 0;
	if (!f)
		return;
	while (fgets(line, sizeof(line), f)) {
		char *v = strchr(line, '=');

		if (!v)
			continue;
		*v++ = '\0';
		v[strcspn(v, "\r\n")] = '\0';
		if (!strcmp(line, "wrong"))
			l->wrong = saturated(v, LOCKOUT_TRIES - 1);
		else if (!strcmp(line, "waits"))
			l->waits = saturated(v, LOCKOUT_WAITS_MAX);
		else if (!strcmp(line, "pending"))
			l->pending = saturated(v, 1);
	}
	fclose(f);
}

bool lockout_save(const char *path, const struct lockout *l)
{
	char tmp[512], dir[512];
	char *slash;
	FILE *f;
	int fd;
	bool ok;

	if (!l->wrong && !l->waits && !l->pending)
		return unlink(path) == 0 || errno == ENOENT;
	snprintf(tmp, sizeof(tmp), "%s.new", path);
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
	if (fd < 0)
		return false;
	fchmod(fd, 0600);
	f = fdopen(fd, "w");
	if (!f) {
		close(fd);
		return false;
	}
	fprintf(f, "wrong=%d\nwaits=%d\npending=%d\n", l->wrong, l->waits, l->pending);
	ok = fflush(f) == 0 && fsync(fd) == 0;
	ok = fclose(f) == 0 && ok;
	if (!ok || rename(tmp, path))
		return false;
	/* The rename is only on disk once the folder is. */
	snprintf(dir, sizeof(dir), "%s", path);
	slash = strrchr(dir, '/');
	if (slash) {
		*(slash == dir ? slash + 1 : slash) = '\0';
		fd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
		if (fd >= 0) {
			fsync(fd);
			close(fd);
		}
	}
	return true;
}
