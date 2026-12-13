/* The web request's file and the Refuse call (device only). */
#pragma once

#include "logic.h"

/* Looks at the request file; it is read only when its inode, time or size changed. True with a valid
 * request in out (which may be expired: the screen counts the time), false (out of kind WEB_NONE) without. */
bool webreq_poll(struct web_request *out);
/* The code of the live request of this id, for the install the screen started itself: false when the file is
 * gone, is another request, another kind or has expired. The caller wipes the code after use. */
bool webreq_code_of(const char *id, double armed_at, const char *sha256, long long size, char code[7]);
/* Root's status file says the request of this id was used (state "done"). */
bool webreq_used(const char *id);
/* Runs `approval refuse <id>` on a thread of its own (the request the screen shows). */
void webreq_refuse(const char *id);
