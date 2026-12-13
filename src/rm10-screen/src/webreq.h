/* The web request's file and the Refuse call (device only). */
#pragma once

#include "logic.h"

/* Looks at the request file; it is read only when its inode, time or size changed. True with a valid
 * request in out (which may be expired: the screen counts the time), false (out of kind WEB_NONE) without. */
bool webreq_poll(struct web_request *out);
/* Runs `approval refuse` on a thread of its own. */
void webreq_refuse(void);
