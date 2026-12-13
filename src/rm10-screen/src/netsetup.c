#include "netsetup.h"

#include <jansson.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "http.h"
#include "webreq.h"

#define SOCK "/run/rm10-extras/screen.sock"
#define BASE "/api/extras/network"
#define SERIAL_PATH "/api/extras/privacy/serial"
#define MEDIA_PATH "/api/extras/privacy/media"
#define SSH_PATH "/api/extras/privacy/ssh"
#define SETUP_PATH "/api/extras/setup/code"
#define STATE_EVERY 5           /* seconds between state reads while idle */
#define PHONE_EVERY 2           /* while the own Wi-Fi is on: a phone joining shows soon */
#define UPDATE_EVERY 1          /* while a check or an update step runs: the bar moves */
#define PHONE_PATH "/api/extras/phone"
#define UPDATE_PATH "/api/extras/update/screen"
#define JOB_LIMIT 90            /* seconds to wait for a join */

static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t wake = PTHREAD_COND_INITIALIZER;
static struct wifi_view view;
/* The hold on Install of an image that is not signed (boot seconds), until its one request is read. The WEB_ARM_S
 * to read it count from the job's copying or approving (logic.c own_arm). */
static struct own_arm own;
static struct {
	bool scan, connect, join, serial, serial_on, media, media_on, ssh, ssh_on, zones, tz, phone, phone_on;
	bool up_check, up_apply, up_unsigned, up_cancel;
	char ssid[33], password[64], tz_zone[48];
	int id;
} want;
static struct tz_zone zones[TZ_MAX];
static int n_zones;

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
	if (json_is_object(json_object_get(root, "timezone"))) {
		json_t *tz = json_object_get(root, "timezone");

		v->tz_known = true;
		snprintf(v->tz_zone, sizeof(v->tz_zone), "%s", str(tz, "zone"));
		v->tz_offset = (int)json_integer_value(json_object_get(tz, "offset"));
	}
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

static void read_media(struct wifi_view *v)
{
	json_t *root;

	if (http_unix(SOCK, "GET", MEDIA_PATH, NULL, body, sizeof(body)) != 200)
		return;
	root = json_loads(body, 0, NULL);
	if (!root)
		return;
	/* An answer without a yes or no is not a state: the row stays unknown rather than showing OFF. */
	if (json_is_boolean(json_object_get(root, "on"))) {
		json_t *g = json_object_get(root, "gadget");

		v->media.known = true;
		v->media.on = media_is_on(json_is_true(json_object_get(root, "on")),
					  json_is_boolean(g) ? json_is_true(g) : -1);
	}
	json_decref(root);
}

static void read_ssh(struct wifi_view *v)
{
	json_t *root;

	if (http_unix(SOCK, "GET", SSH_PATH, NULL, body, sizeof(body)) != 200)
		return;
	root = json_loads(body, 0, NULL);
	if (!root)
		return;
	v->ssh.known = true;
	v->ssh.on = json_is_true(json_object_get(root, "on"));
	v->ssh.forced = json_is_true(json_object_get(root, "forced"));
	v->ssh.has_keys = json_is_true(json_object_get(root, "has_keys"));
	json_decref(root);
}

static void read_setup(struct wifi_view *v)
{
	json_t *root;
	const char *code;

	v->setup_code[0] = '\0';
	if (http_unix(SOCK, "GET", SETUP_PATH, NULL, body, sizeof(body)) != 200)
		return;
	root = json_loads(body, 0, NULL);
	if (!root)
		return;
	code = str(root, "code");
	if (strlen(code) == 6 && strspn(code, "0123456789") == 6) {
		snprintf(v->setup_code, sizeof(v->setup_code), "%s", code);
		v->setup_left = (int)json_integer_value(json_object_get(root, "expires_in"));
	}
	json_decref(root);
}

static void read_phone(struct wifi_view *v)
{
	json_t *root;

	if (http_unix(SOCK, "GET", PHONE_PATH "/state", NULL, body, sizeof(body)) != 200)
		return;
	root = json_loads(body, 0, NULL);
	if (!root)
		return;
	v->phone.on = json_is_true(json_object_get(root, "on"));
	snprintf(v->phone.ssid, sizeof(v->phone.ssid), "%s", str(root, "ssid"));
	snprintf(v->phone.password, sizeof(v->phone.password), "%s", str(root, "password"));
	snprintf(v->phone.page, sizeof(v->phone.page), "%s", str(root, "page"));
	v->phone.phones = (int)json_integer_value(json_object_get(root, "phones"));
	v->phone.left = (int)json_integer_value(json_object_get(root, "expires_in"));
	json_decref(root);
}

/* Starting makes ap0 and restarts its service: a few seconds. */
static void set_phone(bool on)
{
	struct wifi_view v;
	int status = http_unix_wait(SOCK, "POST", on ? PHONE_PATH "/start" : PHONE_PATH "/stop", "{}", body,
				    sizeof(body), 30);
	bool ok = status == 200;

	memset(&v, 0, sizeof(v));
	read_phone(&v);
	pthread_mutex_lock(&lock);
	view.phone = v.phone;
	view.phone.failed = !ok;
	view.phone.clash = on && status == 409;  /* extras: the network around uses 10.42.0.x */
	pthread_mutex_unlock(&lock);
}

/* The updates, as the screen sees them (update.py's screen_state). */
static void read_update(struct wifi_view *v)
{
	json_t *root, *avail, *job;

	if (http_unix(SOCK, "GET", UPDATE_PATH "/state", NULL, body, sizeof(body)) != 200)
		return;
	root = json_loads(body, 0, NULL);
	if (!root)
		return;
	memset(&v->update, 0, sizeof(v->update));
	v->update.known = true;
	v->update.checking = json_is_true(json_object_get(root, "checking"));
	v->update.check_failed = str(root, "error")[0] != '\0';
	v->update.needs_token = json_is_true(json_object_get(root, "needs_token"));
	v->update.checked_at = (time_t)json_number_value(json_object_get(root, "checked_at"));
	snprintf(v->update.current, sizeof(v->update.current), "%s", str(root, "current"));
	avail = json_object_get(root, "available");
	if (json_is_object(avail)) {
		snprintf(v->update.available, sizeof(v->update.available), "%s", str(avail, "version"));
		v->update.avail_signed = json_is_true(json_object_get(avail, "signed"));
		v->update.avail_image = json_is_true(json_object_get(avail, "image"));
		v->update.avail_size = (long)json_integer_value(json_object_get(avail, "size"));
	}
	job = json_object_get(root, "job");
	snprintf(v->update.job, sizeof(v->update.job), "%s", str(job, "state"));
	v->update.pct = (int)json_integer_value(json_object_get(job, "pct"));
	v->update.job_signed = json_is_true(json_object_get(job, "signed"));
	v->update.job_release = !strcmp(str(job, "source"), "release");
	snprintf(v->update.job_id, sizeof(v->update.job_id), "%s", str(job, "id"));
	snprintf(v->update.job_sha, sizeof(v->update.job_sha), "%s", str(job, "sha256"));
	v->update.job_size = (long long)json_integer_value(json_object_get(job, "size"));
	snprintf(v->update.job_version, sizeof(v->update.job_version), "%s", str(job, "version"));
	json_decref(root);
}

/* The install this screen asked for, which is not signed, waits for its code. Root made it and shows it only to
 * the screen: the request file is for this app's group, and the extras service, which relays what is typed on
 * the web, cannot read it. The person held Install on the "not signed" warning, and stands at the device: that
 * is what the code proves. So the screen reads the code itself and sends it back; it is never shown, printed or
 * kept. Without the code (the request was replaced, or expired) the install is cancelled. */
static void approve_own(struct wifi_view *v)
{
	/* The request this screen already answered (or cancelled): the job may still say approving while the
	 * install runs, and that one must not be cancelled. */
	static char handled[sizeof(v->update.job_id)];
	char code[7], req[64];
	bool armed;
	double at, now = boot_seconds();

	pthread_mutex_lock(&lock);
	own_arm_job(&own, v->update.job, now);   /* the 60 s start when the job first shows approving */
	pthread_mutex_unlock(&lock);
	if (strcmp(v->update.job, "approving") || !v->update.job_id[0] || !strcmp(v->update.job_id, handled))
		return;
	snprintf(handled, sizeof(handled), "%s", v->update.job_id);
	/* A job that says "approving" is not enough (the extras service could say it): the person must have held
	 * Install a moment ago, once, and the request must be the one that hold made, for the image the job names. */
	pthread_mutex_lock(&lock);
	armed = own_arm_ok(&own, now);
	at = own.at;
	own_arm_disarm(&own);
	pthread_mutex_unlock(&lock);
	if (!armed) {
		/* No hold behind it, or it came too late: nothing installs, and the job does not hang at approving. */
		http_unix(SOCK, "POST", UPDATE_PATH "/cancel", "{}", body, sizeof(body));
		read_update(v);
		return;
	}
	if (webreq_code_of(v->update.job_id, at, v->update.job_sha, v->update.job_size, code)) {
		snprintf(req, sizeof(req), "{\"id\":\"%s\",\"code\":\"%s\"}", v->update.job_id, code);
		/* A refusal (a wrong code, an id gone) leaves the job at approving: cancel it, as without a code. */
		if (http_unix(SOCK, "POST", UPDATE_PATH "/approve", req, body, sizeof(body)) != 200)
			http_unix(SOCK, "POST", UPDATE_PATH "/cancel", "{}", body, sizeof(body));
	} else {
		http_unix(SOCK, "POST", UPDATE_PATH "/cancel", "{}", body, sizeof(body));
	}
	memset(code, 0, sizeof(code));
	memset(req, 0, sizeof(req));
	read_update(v);
}

static void update_action(bool check, bool apply, bool unsigned_ok, bool cancel)
{
	struct wifi_view v;

	if (check)
		http_unix(SOCK, "POST", UPDATE_PATH "/check", "{}", body, sizeof(body));
	else if (apply)
		http_unix(SOCK, "POST", UPDATE_PATH "/apply", unsigned_ok ? "{\"unsigned\":true}" : "{\"unsigned\":false}",
			  body, sizeof(body));
	else if (cancel)
		http_unix_wait(SOCK, "POST", UPDATE_PATH "/cancel", "{}", body, sizeof(body), 30);
	memset(&v, 0, sizeof(v));
	read_update(&v);
	approve_own(&v);
	pthread_mutex_lock(&lock);
	view.update = v.update;
	pthread_mutex_unlock(&lock);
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

static bool media_asked_on;     /* what the last change asked for: a poll that reads it clears the failure */

/* The helper rebuilds the USB gadget and restarts kvmd: a few seconds. */
static void set_media(bool on)
{
	struct wifi_view v;

	media_asked_on = on;
	bool ok = http_unix_wait(SOCK, "POST", MEDIA_PATH, on ? "{\"on\":true}" : "{\"on\":false}", body,
				 sizeof(body), 30) == 200;

	memset(&v, 0, sizeof(v));
	read_media(&v);
	pthread_mutex_lock(&lock);
	view.media = v.media;
	view.media.failed = !ok;
	pthread_mutex_unlock(&lock);
}

/* Starting or stopping the SSH server takes a moment; the answer carries the new state. */
static void set_ssh(bool on)
{
	struct wifi_view v;
	bool ok = http_unix_wait(SOCK, "POST", SSH_PATH, on ? "{\"on\":true}" : "{\"on\":false}", body,
				 sizeof(body), 15) == 200;

	memset(&v, 0, sizeof(v));
	read_ssh(&v);
	pthread_mutex_lock(&lock);
	view.ssh = v.ssh;
	view.ssh.failed = !ok;
	pthread_mutex_unlock(&lock);
}

/* The zones to pick from, with their offsets: about 450, asked for when the time zone screen opens. */
static void fetch_zones(void)
{
	json_t *root, *it;
	size_t i;
	int n = 0;

	if (http_unix_wait(SOCK, "GET", BASE "/timezones", NULL, body, sizeof(body), 10) != 200)
		return;
	root = json_loads(body, 0, NULL);
	if (!root)
		return;
	pthread_mutex_lock(&lock);
	json_array_foreach(json_object_get(root, "zones"), i, it) {
		if (n >= TZ_MAX)
			break;
		snprintf(zones[n].name, sizeof(zones[n].name), "%s", str(it, "zone"));
		zones[n].offset = (int)json_integer_value(json_object_get(it, "offset"));
		if (zones[n].name[0])
			n++;
	}
	n_zones = n;
	view.zones_seq++;
	pthread_mutex_unlock(&lock);
	json_decref(root);
}

static void set_tz(const char *zone)
{
	json_t *req = json_pack("{s:s}", "zone", zone), *root = NULL, *tz;
	char *text = json_dumps(req, JSON_COMPACT);
	int status = http_unix(SOCK, "POST", BASE "/timezone", text ? text : "{}", body, sizeof(body));

	free(text);
	json_decref(req);
	if (status == 200)
		root = json_loads(body, 0, NULL);
	tz = json_object_get(root, "timezone");
	pthread_mutex_lock(&lock);
	view.tz_busy = want.tz;
	if (json_is_object(tz)) {
		view.tz_known = true;
		snprintf(view.tz_zone, sizeof(view.tz_zone), "%s", str(tz, "zone"));
		view.tz_offset = (int)json_integer_value(json_object_get(tz, "offset"));
	}
	pthread_mutex_unlock(&lock);
	json_decref(root);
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
		bool scan, connect, join, serial, serial_on, media, media_on, ssh, ssh_on, get_zones, tz, phone, phone_on;
		bool up_check, up_apply, up_unsigned, up_cancel;
		char ssid[33], password[64], request[512], tz_zone[48];
		int id;
		struct wifi_view v;

		pthread_mutex_lock(&lock);
		clock_gettime(CLOCK_REALTIME, &until);
		until.tv_sec += update_busy(&view.update) ? UPDATE_EVERY : view.phone.on ? PHONE_EVERY : STATE_EVERY;
		while (!want.scan && !want.connect && !want.join && !want.serial && !want.media && !want.ssh && !want.zones && !want.tz &&
		       !want.phone && !want.up_check && !want.up_apply && !want.up_cancel)
			if (pthread_cond_timedwait(&wake, &lock, &until))
				break;
		/* One request per pass, in the order they run below. The others stay pending for the next pass. */
		scan = connect = join = serial = media = ssh = get_zones = tz = phone = false;
		up_check = up_apply = up_cancel = up_unsigned = false;
		id = want.id;
		serial_on = want.serial_on;
		media_on = want.media_on;
		ssh_on = want.ssh_on;
		phone_on = want.phone_on;
		up_unsigned = want.up_unsigned;
		snprintf(tz_zone, sizeof(tz_zone), "%s", want.tz_zone);
		if (want.serial) {
			serial = true;
			want.serial = false;
		} else if (want.media) {
			media = true;
			want.media = false;
		} else if (want.ssh) {
			ssh = true;
			want.ssh = false;
		} else if (want.phone) {
			phone = true;
			want.phone = false;
		} else if (want.up_check || want.up_apply || want.up_cancel) {
			up_check = want.up_check;
			up_apply = want.up_apply;
			up_cancel = want.up_cancel;
			want.up_check = want.up_apply = want.up_unsigned = want.up_cancel = false;
		} else if (want.tz) {
			tz = true;
			want.tz = false;
		} else if (want.zones) {
			get_zones = true;
			want.zones = false;
		} else if (want.connect || want.join) {
			connect = want.connect;
			join = !connect;
			/* The password is copied only for the request that uses it, then wiped from want. */
			snprintf(ssid, sizeof(ssid), "%s", want.ssid);
			snprintf(password, sizeof(password), "%s", want.password);
			if (connect)
				want.connect = false;
			else
				want.join = false;
			memset(want.password, 0, sizeof(want.password));
		} else if (want.scan) {
			scan = true;
			want.scan = false;
			view.scanning = true;
		}
		v = view;
		pthread_mutex_unlock(&lock);

		if (serial) {
			set_serial(serial_on);
			continue;
		}
		if (media) {
			set_media(media_on);
			continue;
		}
		if (ssh) {
			set_ssh(ssh_on);
			continue;
		}
		if (phone) {
			set_phone(phone_on);
			continue;
		}
		if (up_check || up_apply || up_cancel) {
			update_action(up_check, up_apply, up_unsigned, up_cancel);
			continue;
		}
		if (tz) {
			set_tz(tz_zone);
			continue;
		}
		if (get_zones) {
			fetch_zones();
			continue;
		}
		if (connect || join) {
			json_t *req = connect ? json_pack("{s:s, s:s, s:b}", "ssid", ssid, "password", password,
							  "hidden", 0)
					      : json_pack("{s:i}", "id", id);
			char *text = json_dumps(req, JSON_COMPACT);

			snprintf(request, sizeof(request), "%s", text ? text : "{}");
			if (text)
				memset(text, 0, strlen(text)); /* it holds the Wi-Fi password */
			free(text);
			json_decref(req);
			memset(password, 0, sizeof(password));
			do_job(connect ? BASE "/wifi/connect" : BASE "/wifi/join", request);
			memset(request, 0, sizeof(request));
			continue;
		}

		read_state(&v, saved, ids, &n_saved, current);
		read_serial(&v);
		read_media(&v);
		v.media.failed = media_failed_after_poll(v.media.failed, v.media.known, v.media.on, media_asked_on);
		read_ssh(&v);
		read_setup(&v);
		read_phone(&v);
		read_update(&v);
		approve_own(&v);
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
		if (want.media) {
			v.media.busy = true;
			v.media.failed = false;
		}
		if (want.ssh) {
			v.ssh.busy = true;
			v.ssh.failed = false;
		}
		/* The own Wi-Fi asked to start or stop meanwhile: that answer is still coming. */
		if (want.phone || view.phone.busy)
			v.phone = view.phone;
		if (want.tz) {
			v.tz_busy = true;
			snprintf(v.tz_zone, sizeof(v.tz_zone), "%s", want.tz_zone);
		}
		v.zones_seq = view.zones_seq;
		/* An update action asked for meanwhile: its answer is still coming. */
		if (want.up_check || want.up_apply || want.up_cancel)
			v.update.asked = true;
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

void netsetup_ssh(bool on)
{
	pthread_mutex_lock(&lock);
	want.ssh = true;
	want.ssh_on = on;
	view.ssh.busy = true;
	view.ssh.failed = false;
	pthread_cond_signal(&wake);
	pthread_mutex_unlock(&lock);
}

void netsetup_media(bool on)
{
	pthread_mutex_lock(&lock);
	want.media = true;
	want.media_on = on;
	view.media.busy = true;
	view.media.failed = false;
	pthread_cond_signal(&wake);
	pthread_mutex_unlock(&lock);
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

static void want_update(bool check, bool apply, bool unsigned_ok, bool cancel)
{
	pthread_mutex_lock(&lock);
	if (apply && unsigned_ok)
		own_arm_hold(&own, boot_seconds());
	else
		own_arm_disarm(&own);
	want.up_check = check;
	want.up_apply = apply;
	want.up_unsigned = unsigned_ok;
	want.up_cancel = cancel;
	view.update.asked = true;
	pthread_cond_signal(&wake);
	pthread_mutex_unlock(&lock);
}

void netsetup_update_check(void)
{
	want_update(true, false, false, false);
}

void netsetup_update_apply(bool unsigned_ok)
{
	want_update(false, true, unsigned_ok, false);
}

void netsetup_update_cancel(void)
{
	want_update(false, false, false, true);
}

void netsetup_want_zones(void)
{
	pthread_mutex_lock(&lock);
	want.zones = true;
	pthread_cond_signal(&wake);
	pthread_mutex_unlock(&lock);
}

int netsetup_zones(struct tz_zone *out, int max)
{
	int n;

	pthread_mutex_lock(&lock);
	n = n_zones < max ? n_zones : max;
	memcpy(out, zones, sizeof(*out) * (size_t)n);
	pthread_mutex_unlock(&lock);
	return n;
}

void netsetup_timezone(const char *zone)
{
	pthread_mutex_lock(&lock);
	want.tz = true;
	snprintf(want.tz_zone, sizeof(want.tz_zone), "%s", zone);
	view.tz_busy = true;
	snprintf(view.tz_zone, sizeof(view.tz_zone), "%s", zone);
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

void netsetup_phone(bool on)
{
	pthread_mutex_lock(&lock);
	want.phone = true;
	want.phone_on = on;
	view.phone.busy = true;
	view.phone.failed = false;
	view.phone.clash = false;
	pthread_cond_signal(&wake);
	pthread_mutex_unlock(&lock);
}

void netsetup_get(struct wifi_view *out)
{
	pthread_mutex_lock(&lock);
	*out = view;
	pthread_mutex_unlock(&lock);
}
