#include "http.h"

#include "logic.h"

#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>

static int write_all(int fd, const char *buf, size_t len)
{
	while (len) {
		ssize_t n = write(fd, buf, len);

		if (n < 0 && errno == EINTR)
			continue;
		if (n <= 0)
			return -1;
		buf += n;
		len -= (size_t)n;
	}
	return 0;
}

int http_unix(const char *sock, const char *method, const char *path, const char *body, char *out, size_t out_len)
{
	return http_unix_wait(sock, method, path, body, out, out_len, 2);
}

int http_unix_wait(const char *sock, const char *method, const char *path, const char *body, char *out,
		   size_t out_len, int seconds)
{
	struct sockaddr_un addr = { .sun_family = AF_UNIX };
	struct timeval tv = { .tv_sec = seconds };
	char head[512], *resp = NULL, *p;
	size_t len = 0, cap = 0, body_len = body ? strlen(body) : 0;
	int fd, status = -1;

	if (strlen(sock) >= sizeof(addr.sun_path))
		return -1;
	strcpy(addr.sun_path, sock);
	fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (fd < 0)
		return -1;
	setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
	if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0)
		goto out;

	snprintf(head, sizeof(head),
		 "%s %s HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n"
		 "Content-Type: application/json\r\nContent-Length: %zu\r\n\r\n",
		 method, path, body_len);
	if (write_all(fd, head, strlen(head)) || (body_len && write_all(fd, body, body_len)))
		goto out;

	for (;;) {
		ssize_t n;

		if (cap - len < 4096) {
			char *grown;

			if (cap >= 1 << 20)	/* the APIs answer in a few kB */
				goto out;
			cap = cap ? cap * 2 : 8192;
			grown = realloc(resp, cap);
			if (!grown)
				goto out;
			resp = grown;
		}
		n = read(fd, resp + len, cap - len - 1);
		if (n < 0 && errno == EINTR)
			continue;
		if (n < 0)
			goto out;
		if (n == 0)
			break;
		len += (size_t)n;
	}
	if (!resp)
		goto out;
	resp[len] = '\0';
	if (sscanf(resp, "HTTP/%*d.%*d %d", &status) != 1) {
		status = -1;
		goto out;
	}
	if (out && out_len) {
		p = strstr(resp, "\r\n\r\n");
		p = p ? p + 4 : resp + len;
		snprintf(out, out_len, "%s", p);
	}
out:
	free(resp);
	close(fd);
	return status;
}

int http_unix_get_bytes(const char *sock, const char *path, unsigned char **body, size_t *body_len, size_t max,
			int seconds)
{
	struct sockaddr_un addr = { .sun_family = AF_UNIX };
	struct timeval tv = { .tv_sec = seconds };
	char head[512];
	unsigned char *resp = NULL, *p;
	size_t len = 0, cap = 0, i;
	int fd, status = -1;

	*body = NULL;
	*body_len = 0;
	if (strlen(sock) >= sizeof(addr.sun_path))
		return -1;
	strcpy(addr.sun_path, sock);
	fd = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
	if (fd < 0)
		return -1;
	setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
	setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));
	if (connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0)
		goto out;
	snprintf(head, sizeof(head), "GET %s HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n", path);
	if (write_all(fd, head, strlen(head)))
		goto out;
	for (;;) {
		ssize_t n;

		if (cap - len < 65536) {
			unsigned char *grown;

			if (cap >= max + 4096)
				goto out;
			cap = cap ? cap * 2 : 262144;
			grown = realloc(resp, cap);
			if (!grown)
				goto out;
			resp = grown;
		}
		n = read(fd, resp + len, cap - len);
		if (n < 0 && errno == EINTR)
			continue;
		if (n < 0)
			goto out;
		if (n == 0)
			break;
		len += (size_t)n;
	}
	/* resp is binary and has no NUL after len bytes: read the status line within them, not with sscanf */
	status = resp ? http_status_line(resp, len) : -1;
	if (status < 0)
		goto out;
	for (p = NULL, i = 0; i + 3 < len; i++)
		if (!memcmp(resp + i, "\r\n\r\n", 4)) {
			p = resp + i + 4;
			break;
		}
	if (!p || (size_t)(resp + len - p) > max) {
		status = -1;
		goto out;
	}
	*body_len = (size_t)(resp + len - p);
	memmove(resp, p, *body_len);
	*body = resp;
	resp = NULL;
out:
	free(resp);
	close(fd);
	return status;
}
