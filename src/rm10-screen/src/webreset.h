/* The web reset's status file and the web setup flag (device only). */
#pragma once

#include "logic.h"

/* Reads both; result WRR_NONE when the status file is missing or not valid. */
void webreset_read(struct web_reset_view *out);
