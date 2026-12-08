#include "settings.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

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
		}
	}
	fclose(f);
}

bool settings_save(const char *path, const struct settings *s)
{
	char tmp[512];
	FILE *f;
	bool ok;

	snprintf(tmp, sizeof(tmp), "%s.new", path);
	f = fopen(tmp, "w");
	if (!f)
		return false;
	fprintf(f, "lang=%s\nbrightness=%d\nsleep=%d\n", lang_code(s->lang), s->brightness, s->sleep_s);
	ok = fflush(f) == 0;
	ok = fclose(f) == 0 && ok;
	return ok && rename(tmp, path) == 0;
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
