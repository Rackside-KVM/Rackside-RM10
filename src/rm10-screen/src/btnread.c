/* The button recovery's view: the file the root daemon writes (atomically, 0644, no secret: the numbers to press
 * are never in it). */
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

#include "btnread.h"

#define BUTTON_RECOVERY_FILE "/run/rm10/button-recovery.json"

void btnread_read(struct button_recovery_view *out)
{
	btnread_read_file(BUTTON_RECOVERY_FILE, out);
}

void btnread_read_file(const char *path, struct button_recovery_view *out)
{
	char text[BTNREAD_MAX];
	ssize_t n;
	int fd;

	memset(out, 0, sizeof(*out));
	fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
	if (fd < 0)
		return;
	n = read(fd, text, sizeof(text));
	close(fd);
	if (n <= 0 || n >= BTNREAD_MAX)
		return;
	text[n] = '\0';
	if (strlen(text) != (size_t)n)
		return;     /* a NUL in the middle is not the daemon's */
	/* A file that is not exactly what the daemon writes says nothing. */
	button_recovery_parse(text, out);
}
