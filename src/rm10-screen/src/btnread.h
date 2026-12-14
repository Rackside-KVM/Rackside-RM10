/* The button recovery's view file (device only). */
#pragma once

#include "logic.h"

/* Reads root's file; phase BRP_NONE when it is missing or not valid. */
void btnread_read(struct button_recovery_view *out);
/* The same from any path (the tests). Nothing is read from a symlink, from a file of BTNREAD_MAX bytes or more
 * (the daemon's text is about 150), or from one that is not exactly what the parser takes. */
#define BTNREAD_MAX 512
void btnread_read_file(const char *path, struct button_recovery_view *out);
