/* Live picture of the HDMI input for the front screen, on a thread of its own. */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#define PREVIEW_W 320
#define PREVIEW_H 180

/* While wanted, the thread keeps the video on (kvmd's websocket) and takes about 15 frames a second from the
 * small frame the streamer writes in a file (pvshm.h); without that file, 2 a second from its /snapshot. */
void preview_init(void);
void preview_want(bool on);
/* Copies the latest frame (XRGB8888, PREVIEW_W x PREVIEW_H) when newer than *seq; false when nothing new. */
bool preview_take(uint32_t *dst, unsigned *seq);
