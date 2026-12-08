/* The screen's settings, kept across restarts in a key=value file. */
#pragma once

#include <stdbool.h>

#include "logic.h"

#define BRIGHTNESS_MIN 5
#define BRIGHTNESS_DEFAULT 80
#define SLEEP_DEFAULT 60

struct settings {
	enum lang lang;
	int brightness; /* backlight, BRIGHTNESS_MIN to 100 percent */
	int sleep_s;    /* backlight off after this long without touches: 30, 60 or 300; 0 never */
	char pin[96];   /* "salt:hash" of the screen PIN (see pin_hash), "" with none */
};

/* The sleep times the Display screen offers, in its order. */
extern const int settings_sleep_choices[4];
bool settings_sleep_valid(int s);

/* Reads path; unknown, missing or invalid values get their defaults. */
void settings_load(const char *path, struct settings *s);
/* Writes path through a temporary file; false on error. */
bool settings_save(const char *path, const struct settings *s);
/* The PIN: set one (a new random salt; false if pin is not PIN_LEN digits or no randomness), clear it
 * (pin NULL), check one. */
bool settings_set_pin(struct settings *s, const char *pin);
bool settings_has_pin(const struct settings *s);
bool settings_pin_ok(const struct settings *s, const char *pin);

/* True when path changed since the last call (also on the first call). */
bool settings_changed(const char *path);
