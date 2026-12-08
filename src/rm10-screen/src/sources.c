#include "sources.h"

#include <arpa/inet.h>
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <ifaddrs.h>
#include <jansson.h>
#include <linux/v4l2-subdev.h>
#include <net/if.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <unistd.h>

#include "http.h"

#define KVMD_SOCK "/run/kvmd/kvmd.sock"

static void read_line(const char *path, char *buf, size_t len)
{
	FILE *f = fopen(path, "r");

	buf[0] = '\0';
	if (!f)
		return;
	if (fgets(buf, (int)len, f))
		buf[strcspn(buf, "\r\n")] = '\0';
	fclose(f);
}

/* KEY=value or KEY="value" from os-release */
static void os_release(const char *key, char *buf, size_t len)
{
	FILE *f = fopen("/etc/os-release", "r");
	char line[256];
	size_t klen = strlen(key);

	buf[0] = '\0';
	if (!f)
		return;
	while (fgets(line, sizeof(line), f)) {
		char *v;

		if (strncmp(line, key, klen) || line[klen] != '=')
			continue;
		v = line + klen + 1;
		v[strcspn(v, "\r\n")] = '\0';
		if (*v == '"') {
			v++;
			v[strcspn(v, "\"")] = '\0';
		}
		snprintf(buf, len, "%s", v);
		break;
	}
	fclose(f);
}

void sources_init(struct state *st)
{
	char raw[64];

	os_release("NAME", st->os_name, sizeof(st->os_name));
	os_release("VERSION_ID", st->os_version, sizeof(st->os_version));
	os_release("BUILD_ID", st->build, sizeof(st->build));
	read_line("/proc/device-tree/serial-number", raw, sizeof(raw));
	upper_copy(st->serial, sizeof(st->serial), raw);
	st->watching = -1;
}

/* Interface of the default route with the lowest metric, from /proc/net/route. */
static bool default_iface(char *name, size_t len)
{
	FILE *f = fopen("/proc/net/route", "r");
	char line[256], iface[IF_NAMESIZE];
	unsigned long dest, flags;
	int metric, best = -1;

	if (!f)
		return false;
	while (fgets(line, sizeof(line), f)) {
		if (sscanf(line, "%15s %lx %*x %lx %*d %*d %d", iface, &dest, &flags, &metric) != 4)
			continue;
		if (dest != 0 || !(flags & 1 /* RTF_UP */))
			continue;
		if (best < 0 || metric < best) {
			best = metric;
			snprintf(name, len, "%s", iface);
		}
	}
	fclose(f);
	return best >= 0;
}

static void read_address(struct state *st)
{
	struct ifaddrs *list, *ifa;
	char iface[IF_NAMESIZE];

	st->address[0] = '\0';
	if (!default_iface(iface, sizeof(iface)) || getifaddrs(&list))
		return;
	for (ifa = list; ifa; ifa = ifa->ifa_next) {
		if (!ifa->ifa_addr || ifa->ifa_addr->sa_family != AF_INET || strcmp(ifa->ifa_name, iface))
			continue;
		inet_ntop(AF_INET, &((struct sockaddr_in *)ifa->ifa_addr)->sin_addr, st->address,
			  sizeof(st->address));
		break;
	}
	freeifaddrs(list);
}

void sources_poll_fast(struct state *st)
{
	char buf[64];

	st->now = time(NULL);
	read_line("/proc/uptime", buf, sizeof(buf));
	st->uptime_s = strtol(buf, NULL, 10);
	if (gethostname(st->host, sizeof(st->host)))
		st->host[0] = '\0';
	st->host[sizeof(st->host) - 1] = '\0';
	read_address(st);
}

/* The HDMI capture chip's subdevice, found by name (its number depends on probe order). */
static int open_capture(void)
{
	static char path[300];
	DIR *dir;
	struct dirent *e;

	if (!path[0]) {
		dir = opendir("/sys/class/video4linux");
		if (!dir)
			return -1;
		while ((e = readdir(dir))) {
			char name_path[300], name[64];

			if (strncmp(e->d_name, "v4l-subdev", 10))
				continue;
			snprintf(name_path, sizeof(name_path), "/sys/class/video4linux/%s/name", e->d_name);
			read_line(name_path, name, sizeof(name));
			if (strcasestr(name, "lt6911")) {
				snprintf(path, sizeof(path), "/dev/%s", e->d_name);
				break;
			}
		}
		closedir(dir);
		if (!path[0])
			return -1;
	}
	return open(path, O_RDWR | O_CLOEXEC);
}

/* The chip reports the input's timings even while nobody is watching. */
static void read_hdmi(struct state *st)
{
	struct v4l2_dv_timings t = { 0 };
	int fd = open_capture();

	st->hdmi_signal = false;
	if (fd < 0)
		return;
	if (!ioctl(fd, VIDIOC_SUBDEV_QUERY_DV_TIMINGS, &t) && t.type == V4L2_DV_BT_656_1120 && t.bt.width) {
		st->hdmi_signal = true;
		st->hdmi_width = (int)t.bt.width;
		st->hdmi_height = (int)t.bt.height;
	}
	close(fd);
}

/*
 * Viewers, from kvmd's streamer state: MJPEG clients, plus one when the H.264 sink (WebRTC through
 * Janus) has any. kvmd does not count WebRTC viewers one by one.
 */
static void read_kvmd(struct state *st)
{
	static char body[65536];
	json_t *root, *streamer, *v;
	int status = http_unix(KVMD_SOCK, "GET", "/streamer", NULL, body, sizeof(body));

	st->video_ready = status == 200;
	if (status != 200) {
		st->watching = -1;
		return;
	}
	root = json_loads(body, 0, NULL);
	streamer = json_object_get(json_object_get(root, "result"), "streamer");
	st->watching = 0;
	if (json_is_object(streamer)) {
		v = json_object_get(json_object_get(streamer, "stream"), "clients");
		if (json_is_integer(v))
			st->watching = (int)json_integer_value(v);
		v = json_object_get(json_object_get(json_object_get(streamer, "sinks"), "h264"), "has_clients");
		if (json_is_true(v))
			st->watching++;
	}
	json_decref(root);

	if (!st->model[0] && http_unix(KVMD_SOCK, "GET", "/info?fields=system", NULL, body, sizeof(body)) == 200) {
		root = json_loads(body, 0, NULL);
		v = json_object_get(json_object_get(json_object_get(json_object_get(root, "result"), "system"),
						    "platform"), "model");
		if (json_is_string(v))
			snprintf(st->model, sizeof(st->model), "%s", json_string_value(v));
		json_decref(root);
	}
}

static bool port_listens(int port)
{
	struct sockaddr_in addr = { .sin_family = AF_INET, .sin_port = htons(port) };
	int fd = socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC, 0);
	bool ok;

	if (fd < 0)
		return false;
	addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	ok = connect(fd, (struct sockaddr *)&addr, sizeof(addr)) == 0;
	close(fd);
	return ok;
}

void sources_poll_slow(struct state *st)
{
	read_hdmi(st);
	read_kvmd(st);
	if (!st->web_ready)
		st->web_ready = port_listens(443);
}
