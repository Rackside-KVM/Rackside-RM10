#include "settings.h"

#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

void settings_load(const char *path, struct settings *s)
{
	FILE *f = fopen(path, "r");
	char line[128];

	s->lang = LANG_EN;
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
	fprintf(f, "lang=%s\n", lang_code(s->lang));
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
