/* Tiny HTTP/1.0 client over a unix socket, for the local APIs (kvmd, extras). */
#pragma once

#include <stddef.h>

/*
 * Sends one request and reads the whole answer, with a short timeout (the APIs are local).
 * body may be NULL. The response body lands in out (NUL-terminated, cut to out_len - 1).
 * Returns the HTTP status, or -1 on a socket error.
 */
int http_unix(const char *sock, const char *method, const char *path, const char *body, char *out, size_t out_len);
/* The same, waiting up to seconds for each read and write (a Wi-Fi scan takes several). */
int http_unix_wait(const char *sock, const char *method, const char *path, const char *body, char *out,
		   size_t out_len, int seconds);
/*
 * GET of a binary body (a JPEG) of up to max bytes, into a buffer the caller frees. Returns the HTTP
 * status, or -1 on a socket error or a body over max.
 */
int http_unix_get_bytes(const char *sock, const char *path, unsigned char **body, size_t *body_len, size_t max,
			int seconds);
