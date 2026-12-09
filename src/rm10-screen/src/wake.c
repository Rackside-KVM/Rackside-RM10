/* Wake: what the app's Wake does, from the front screen. kvmd jiggles the mouse once, as its jiggler does
 * (send_mouse_jiggle, patches/kvmd 0005), and gets a Shift press; most sleeping computers wake on either. */
#include "wake.h"

#include <pthread.h>
#include <stdio.h>

#include "http.h"

#define KVMD_SOCK "/run/kvmd/kvmd.sock"

static void *send_wake(void *arg)
{
	char out[512];

	/* The jiggle answers when it is done, about a second later. */
	if (http_unix_wait(KVMD_SOCK, "POST", "/hid/events/send_mouse_jiggle", NULL, out, sizeof(out), 5) != 200)
		fprintf(stderr, "wake: mouse jiggle failed\n");
	if (http_unix(KVMD_SOCK, "POST", "/hid/events/send_key?key=ShiftLeft", NULL, out, sizeof(out)) != 200)
		fprintf(stderr, "wake: Shift failed\n");
	return NULL;
}

void wake_send(void)
{
	pthread_t t;

	/* Off the screen's thread: the jiggle takes about a second. */
	if (pthread_create(&t, NULL, send_wake, NULL) == 0)
		pthread_detach(t);
}
