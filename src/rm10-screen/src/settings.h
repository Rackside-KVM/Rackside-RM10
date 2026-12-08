/* The screen's settings, kept across restarts in a key=value file. */
#pragma once

#include <stdbool.h>

#include "logic.h"

struct settings {
	enum lang lang;
};

/* Reads path; unknown or missing values keep their defaults. */
void settings_load(const char *path, struct settings *s);
/* Writes path through a temporary file; false on error. */
bool settings_save(const char *path, const struct settings *s);
/* True when path changed since the last call (also on the first call). */
bool settings_changed(const char *path);
