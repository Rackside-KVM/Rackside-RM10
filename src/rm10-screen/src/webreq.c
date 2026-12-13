/* The web request for root, read from the file the root helper writes (see webcode.c), and the Refuse
 * button's call to that helper. The file is 0640 root:rm10-screen, so this app reads it itself and the
 * extras service, which relays what the person types, never has the code. Nothing here prints the code. */
#include <fcntl.h>
#include <jansson.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>

#include "ui.h"
#include "webreq.h"

#ifndef WEB_REQUEST_FILE
#define WEB_REQUEST_FILE "/run/rm10-approval/request.json"
#endif
#define WEB_FILE_MAX 4096

static const char *str(json_t *obj, const char *key)
{
	json_t *v = json_object_get(obj, key);

	return json_is_string(v) ? json_string_value(v) : NULL;
}

/* Reads and checks the file: false when it is missing, too big, not JSON or not valid. */
static bool read_request(struct web_request *out)
{
	char text[WEB_FILE_MAX];
	struct web_fields f;
	json_t *root, *subject, *v;
	ssize_t n;
	int fd = open(WEB_REQUEST_FILE, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
	bool ok;

	if (fd < 0)
		return false;
	n = read(fd, text, sizeof(text) - 1);
	close(fd);
	if (n <= 0 || n >= (ssize_t)sizeof(text) - 1)
		goto wipe;
	text[n] = '\0';
	root = json_loads(text, 0, NULL);
	memset(text, 0, sizeof(text));
	if (!json_is_object(root)) {
		json_decref(root);
		return false;
	}
	memset(&f, 0, sizeof(f));
	f.kind = str(root, "kind");
	f.id = str(root, "id");
	f.code = str(root, "code");
	subject = json_object_get(root, "subject");
	if (json_is_object(subject)) {
		f.fingerprint = str(subject, "fingerprint");
		f.comment = str(subject, "comment");
		f.sha256 = str(subject, "sha256");
		v = json_object_get(subject, "size");
		if (json_is_integer(v)) {
			f.has_size = true;
			f.size = json_integer_value(v);
		}
	}
	v = json_object_get(root, "expires_at");
	if (json_is_real(v) || json_is_integer(v)) {
		f.has_expires = true;
		f.expires_at = json_number_value(v);
	}
	ok = web_request_parse(&f, out);
	json_decref(root);
	return ok;
wipe:
	memset(text, 0, sizeof(text));
	return false;
}

bool webreq_poll(struct web_request *out)
{
	static struct {
		bool seen;
		ino_t ino;
		time_t sec;
		long nsec;
		off_t size;
	} last;
	static struct web_request cached;
	struct stat st;

	if (stat(WEB_REQUEST_FILE, &st) != 0) {
		last.seen = false;
		memset(&cached, 0, sizeof(cached));
	} else if (!last.seen || st.st_ino != last.ino || st.st_mtim.tv_sec != last.sec ||
		   st.st_mtim.tv_nsec != last.nsec || st.st_size != last.size) {
		/* Changed: read it once. A bad file counts as no request, and is not read again until it changes. */
		last.seen = true;
		last.ino = st.st_ino;
		last.sec = st.st_mtim.tv_sec;
		last.nsec = st.st_mtim.tv_nsec;
		last.size = st.st_size;
		memset(&cached, 0, sizeof(cached));
		read_request(&cached);
	}
	*out = cached;
	return cached.kind != WEB_NONE;
}

bool webreq_code_of(const char *id, double armed_at, const char *sha256, long long size, char code[7])
{
	struct web_request r;

	if (!read_request(&r) || strcmp(r.id, id) || !web_left(&r, boot_seconds()) ||
	    !web_own_accept(&r, armed_at, boot_seconds(), sha256, size)) {
		memset(&r, 0, sizeof(r));
		return false;
	}
	memcpy(code, r.code, 7);
	memset(&r, 0, sizeof(r));
	return true;
}

#ifndef WEB_STATUS_FILE
#define WEB_STATUS_FILE "/run/rm10-approval-status/status.json"
#endif

/* Root's status (0644, no code): true when the request of this id ended as used. */
bool webreq_used(const char *id)
{
	char text[WEB_FILE_MAX];
	json_t *root;
	const char *state, *got;
	ssize_t n;
	bool used;
	int fd = open(WEB_STATUS_FILE, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);

	if (fd < 0)
		return false;
	n = read(fd, text, sizeof(text) - 1);
	close(fd);
	if (n <= 0 || n >= (ssize_t)sizeof(text) - 1)
		return false;
	text[n] = '\0';
	root = json_loads(text, 0, NULL);
	if (!json_is_object(root)) {
		json_decref(root);
		return false;
	}
	state = str(root, "state");
	got = str(root, "id");
	used = state && got && !strcmp(state, "done") && !strcmp(got, id);
	json_decref(root);
	return used;
}

/* Off the UI thread: sudo can take a moment. Only this one command is allowed to the app's user (sudoers). */
static void *refuse_thread(void *arg)
{
	char cmd[128];

	/* The id was checked as 16 hex digits before this thread started. */
	snprintf(cmd, sizeof(cmd), "sudo -n /usr/libexec/rm10-extras/approval refuse %s >/dev/null 2>&1", (const char *)arg);
	if (system(cmd) != 0)
		fprintf(stderr, "refuse failed\n");
	free(arg);
	return NULL;
}

void webreq_refuse(const char *id)
{
	pthread_t t;
	char *copy;
	size_t i;

	if (!id || strlen(id) != 16)
		return;
	for (i = 0; i < 16; i++)
		if (!((id[i] >= '0' && id[i] <= '9') || (id[i] >= 'a' && id[i] <= 'f')))
			return;
	copy = strdup(id);
	if (copy && pthread_create(&t, NULL, refuse_thread, copy) == 0)
		pthread_detach(t);
	else
		free(copy);
}
