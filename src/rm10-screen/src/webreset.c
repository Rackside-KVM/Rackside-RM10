/* The web reset's progress (device only): root's status file, which rm10-web-reset.service rewrites at each
 * start and end (0644, no secret), and the flag the web setup leaves while there is no password. */
#include <fcntl.h>
#include <jansson.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "webreset.h"

#ifndef WEB_RESET_FILE
#define WEB_RESET_FILE "/run/rm10/web-reset.json"
#endif
#ifndef WEB_SETUP_FLAG
#define WEB_SETUP_FLAG "/run/rm10/web-setup"
#endif

void webreset_read(struct web_reset_view *out)
{
	char text[256];
	json_t *root, *at, *result, *step;
	ssize_t n;
	int fd;

	memset(out, 0, sizeof(*out));
	out->no_password = access(WEB_SETUP_FLAG, F_OK) == 0;
	fd = open(WEB_RESET_FILE, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
	if (fd < 0)
		return;
	n = read(fd, text, sizeof(text) - 1);
	close(fd);
	if (n <= 0)
		return;
	text[n] = '\0';
	root = json_loads(text, 0, NULL);
	result = json_object_get(root, "result");
	at = json_object_get(root, "at");
	step = json_object_get(root, "step");
	/* A file that is not exactly what the script writes says nothing. */
	if (json_is_string(result) && json_is_integer(at) && json_integer_value(at) >= 0) {
		out->result = web_reset_result_of(json_string_value(result));
		out->at = (double)json_integer_value(at);
		if (json_is_string(step))
			snprintf(out->step, sizeof(out->step), "%s", json_string_value(step));
	}
	json_decref(root);
}
