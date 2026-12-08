#include "netsetup.h"

#include <jansson.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "http.h"

#define SOCK "/run/rm10-extras/screen.sock"
#define BASE "/api/extras/network"
#define SERIAL_PATH "/api/extras/privacy/serial"
#define STATE_EVERY 5           /* seconds between state reads while idle */
#define JOB_LIMIT 90            /* seconds to wait for a join */

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t wake = PTHREAD_COND_INITIALIZER;
static struct wifi_view view;
static struct {
	bool scan, connect, join, serial, serial_on;
	char ssid[33], password[64];
	int id;
} want;

static char body[262144];

static enum wifi_sec sec_of(const char *s)
{
	if (!s || !strcmp(s, "open"))
		return SEC_OPEN;
	if (!strcmp(s, "psk"))
		return SEC_PSK;
	if (!strcmp(s, "sae"))
		return SEC_SAE;
	return SEC_OTHER;
}

static const char *str(json_t *obj, const char *key)
{
	json_t *v = json_object_get(obj, key);

	return json_is_string(v) ? json_string_value(v) : "";
}

/* Reads /state: saved networks, the current one, the cable, the running job. */
static void read_state(struct wifi_view *v, char saved[][33], int *saved_ids, int *n_saved, char *current)
{
	json_t *root, *wifi, *list, *job, *it;
	size_t i;

	if (http_unix(SOCK, "GET", BASE "/state", NULL, body, sizeof(body)) != 200)
		return;
	root = json_loads(body, 0, NULL);
	if (!root)
		return;
	wifi = json_object_get(root, "wifi");
	current[0] = '\0';
	if (!strcmp(str(wifi, "state"), "COMPLETED"))
		snprintf(current, 33, "%s", str(wifi, "ssid"));
	list = json_object_get(root, "saved");
	*n_saved = 0;
	json_array_foreach(list, i, it) {
		if (*n_saved >= WIFI_MAX)
			break;
		snprintf(saved[*n_saved], 33, "%s", str(it, "ssid"));
		saved_ids[*n_saved] = (int)json_integer_value(json_object_get(it, "id"));
		(*n_saved)++;
	}
	snprintf(v->first_saved, sizeof(v->first_saved), "%s", *n_saved ? saved[0] : "");
	v->cable_carrier = json_is_true(json_object_get(json_object_get(root, "cable"), "carrier"));
	v->cable_static = !strcmp(str(json_object_get(root, "cable"), "mode"), "static");
	snprintf(v->cable_ip, sizeof(v->cable_ip), "%s",
		 str(json_array_get(json_object_get(json_object_get(root, "cable"), "ip"), 0), "address"));
	snprintf(v->wifi_ip, sizeof(v->wifi_ip), "%s",
		 str(json_array_get(json_object_get(wifi, "ip"), 0), "address"));
	snprintf(v->wifi_ssid, sizeof(v->wifi_ssid), "%s", current);
	job = json_object_get(root, "job");
	if (json_object_size(job)) {
		const char *st = str(job, "state");

		v->job = !strcmp(st, "running") ? JOB_RUNNING : !strcmp(st, "done") ? JOB_DONE : JOB_FAILED;
		snprintf(v->job_error, sizeof(v->job_error), "%s", str(job, "error"));
		if (str(job, "ssid")[0])
			snprintf(v->job_ssid, sizeof(v->job_ssid), "%s", str(job, "ssid"));
	}
	json_decref(root);
}

static void do_scan(struct wifi_view *v, char saved[][33], const int *saved_ids, int n_saved, const char *current)
{
	json_t *root, *list, *it;
	size_t i;
	int s;

	v->count = 0;
	v->scan_failed = true;
	if (http_unix_wait(SOCK, "POST", BASE "/wifi/scan", "{}", body, sizeof(body), 15) != 200)
		return;
	root = json_loads(body, 0, NULL);
	list = json_object_get(root, "networks");
	json_array_foreach(list, i, it) {
		struct wifi_net *n;

		if (v->count >= WIFI_MAX)
			break;
		n = &v->nets[v->count++];
		memset(n, 0, sizeof(*n));
		snprintf(n->ssid, sizeof(n->ssid), "%s", str(it, "ssid"));
		n->signal = (int)json_integer_value(json_object_get(it, "signal"));
		n->sec = sec_of(str(it, "security"));
		n->saved = json_is_true(json_object_get(it, "saved"));
		n->saved_id = -1;
		for (s = 0; s < n_saved; s++)
			if (!strcmp(saved[s], n->ssid))
				n->saved_id = saved_ids[s];
		n->current = current[0] && !strcmp(current, n->ssid);
	}
	v->scan_failed = root == NULL;
	json_decref(root);
}

static void read_serial(struct wifi_view *v)
{
	json_t *root;

	if (http_unix(SOCK, "GET", SERIAL_PATH, NULL, body, sizeof(body)) != 200)
		return;
	root = json_loads(body, 0, NULL);
	if (!root)
		return;
	v->serial.known = true;
	v->serial.on = json_is_true(json_object_get(root, "on"));
	v->serial.forced = json_is_true(json_object_get(root, "forced"));
	v->serial.root_password = json_is_true(json_object_get(root, "root_password"));
	json_decref(root);
}

/* The helper reconnects the USB gadget: it takes a few seconds, hence the wait. */
static void set_serial(bool on)
{
	struct wifi_view v;
	bool ok = http_unix_wait(SOCK, "POST", SERIAL_PATH, on ? "{\"on\":true}" : "{\"on\":false}", body,
				 sizeof(body), 30) == 200;

	memset(&v, 0, sizeof(v));
	read_serial(&v);
	pthread_mutex_lock(&lock);
	view.serial = v.serial;
	view.serial.failed = !ok;
	pthread_mutex_unlock(&lock);
}

/* Starts a join and follows the job until it ends. */
static void do_job(const char *path, const char *request)
{
	char saved[WIFI_MAX][33], current[33];
	int ids[WIFI_MAX], n = 0, waited;
	struct wifi_view v;
	int status = http_unix(SOCK, "POST", path, request, body, sizeof(body));

	if (status != 202) {
		json_t *root = json_loads(body, 0, NULL);

		pthread_mutex_lock(&lock);
		view.job = JOB_FAILED;
		snprintf(view.job_error, sizeof(view.job_error), "%s",
			 root ? str(root, "error") : "The device did not answer");
		pthread_mutex_unlock(&lock);
		json_decref(root);
		return;
	}
	for (waited = 0; waited < JOB_LIMIT; waited++) {
		sleep(1);
		pthread_mutex_lock(&lock);
		v = view;
		pthread_mutex_unlock(&lock);
		read_state(&v, saved, ids, &n, current);
		pthread_mutex_lock(&lock);
		view.job = v.job;
		snprintf(view.job_error, sizeof(view.job_error), "%s", v.job_error);
		view.cable_carrier = v.cable_carrier;
		snprintf(view.first_saved, sizeof(view.first_saved), "%s", v.first_saved);
		pthread_mutex_unlock(&lock);
		if (v.job != JOB_RUNNING)
			return;
	}
	pthread_mutex_lock(&lock);
	view.job = JOB_FAILED;
	snprintf(view.job_error, sizeof(view.job_error), "%s", "The network did not answer");
	pthread_mutex_unlock(&lock);
}

static void *worker(void *arg)
{
	char saved[WIFI_MAX][33], current[33] = "";
	int ids[WIFI_MAX], n_saved = 0;

	for (;;) {
		struct timespec until;
		bool scan, connect, join, serial, serial_on;
		char ssid[33], password[64], request[512];
		int id;
		struct wifi_view v;

		pthread_mutex_lock(&lock);
		clock_gettime(CLOCK_REALTIME, &until);
		until.tv_sec += STATE_EVERY;
		while (!want.scan && !want.connect && !want.join && !want.serial)
			if (pthread_cond_timedwait(&wake, &lock, &until))
				break;
		scan = want.scan;
		connect = want.connect;
		join = want.join;
		snprintf(ssid, sizeof(ssid), "%s", want.ssid);
		snprintf(password, sizeof(password), "%s", want.password);
		id = want.id;
		serial = want.serial;
		serial_on = want.serial_on;
		memset(want.password, 0, sizeof(want.password));
		want.scan = want.connect = want.join = want.serial = false;
		if (scan)
			view.scanning = true;
		v = view;
		pthread_mutex_unlock(&lock);

		if (serial) {
			set_serial(serial_on);
			continue;
		}
		if (connect || join) {
			json_t *req = connect ? json_pack("{s:s, s:s, s:b}", "ssid", ssid, "password", password,
							  "hidden", 0)
					      : json_pack("{s:i}", "id", id);
			char *text = json_dumps(req, JSON_COMPACT);

			snprintf(request, sizeof(request), "%s", text ? text : "{}");
			free(text);
			json_decref(req);
			memset(password, 0, sizeof(password));
			do_job(connect ? BASE "/wifi/connect" : BASE "/wifi/join", request);
			memset(request, 0, sizeof(request));
			continue;
		}

		read_state(&v, saved, ids, &n_saved, current);
		read_serial(&v);
		if (scan) {
			do_scan(&v, saved, ids, n_saved, current);
			v.scanned = true;
			v.scanning = false;
		}
		pthread_mutex_lock(&lock);
		/* A join started meanwhile owns the job fields. */
		if (view.job == JOB_RUNNING) {
			v.job = view.job;
			snprintf(v.job_ssid, sizeof(v.job_ssid), "%s", view.job_ssid);
		}
		if (!scan) {
			v.count = view.count;
			memcpy(v.nets, view.nets, sizeof(v.nets));
			v.scanned = view.scanned;
			v.scanning = view.scanning;
			v.scan_failed = view.scan_failed;
		}
		/* A switch asked for meanwhile stays busy until it runs. */
		if (want.serial) {
			v.serial.busy = true;
			v.serial.failed = false;
		}
		view = v;
		pthread_mutex_unlock(&lock);
	}
	return NULL;
}

void netsetup_start(void)
{
	pthread_t t;

	pthread_create(&t, NULL, worker, NULL);
	pthread_detach(t);
}

void netsetup_serial(bool on)
{
	pthread_mutex_lock(&lock);
	want.serial = true;
	want.serial_on = on;
	view.serial.busy = true;
	view.serial.failed = false;
	pthread_cond_signal(&wake);
	pthread_mutex_unlock(&lock);
}

void netsetup_scan(void)
{
	pthread_mutex_lock(&lock);
	want.scan = true;
	view.scanned = false;   /* "Searching" until the new list lands */
	pthread_cond_signal(&wake);
	pthread_mutex_unlock(&lock);
}

static void start_job(const char *ssid)
{
	view.job = JOB_RUNNING;
	view.job_error[0] = '\0';
	snprintf(view.job_ssid, sizeof(view.job_ssid), "%s", ssid);
	pthread_cond_signal(&wake);
}

void netsetup_connect(const char *ssid, const char *password)
{
	pthread_mutex_lock(&lock);
	want.connect = true;
	snprintf(want.ssid, sizeof(want.ssid), "%s", ssid);
	snprintf(want.password, sizeof(want.password), "%s", password);
	start_job(ssid);
	pthread_mutex_unlock(&lock);
}

void netsetup_join_saved(int id, const char *ssid)
{
	pthread_mutex_lock(&lock);
	want.join = true;
	want.id = id;
	snprintf(want.ssid, sizeof(want.ssid), "%s", ssid);
	start_job(ssid);
	pthread_mutex_unlock(&lock);
}

void netsetup_get(struct wifi_view *out)
{
	pthread_mutex_lock(&lock);
	*out = view;
	pthread_mutex_unlock(&lock);
}
