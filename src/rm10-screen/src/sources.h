/* Where the screens' data comes from on the device: the system, the capture chip and kvmd. */
#pragma once

#include "logic.h"

/* Things that do not change while running (os-release, serial). */
void sources_init(struct state *st);
/* Fast reads, every second: clock, uptime, host name, address, HDMI input. */
void sources_poll_fast(struct state *st);
/* Slower reads, every few seconds: HDMI output, kvmd, web server. */
void sources_poll_slow(struct state *st);
