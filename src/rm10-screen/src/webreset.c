/* The web reset's progress (device only): root's status file, which rm10-web-reset.service rewrites at each
 * start and end (0644, no secret), and the flag the web setup leaves while there is no password. */
#include <fcntl.h>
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
	/* A file that is not exactly what the script writes says nothing. */
	web_reset_parse(text, out);
}
