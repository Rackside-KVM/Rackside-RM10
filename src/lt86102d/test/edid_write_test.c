/* Emulate the splitter, never open real GPIO, I2C or video devices. */
#define LT86102D_TEST
#define ioctl test_ioctl
#define nanosleep test_nanosleep
#define clock_gettime test_clock_gettime
#include "../lt86102d.c"
#undef ioctl
#undef nanosleep
#undef clock_gettime
#include <assert.h>
#include <sys/socket.h>
#include <sys/un.h>

static uint8_t sink[256], monitor[256], published[256], selected, offset, pos, port;
static uint8_t hpd;
static int writes, fail_pos = -1, raised, fail_88, fail_read;
static uint8_t irq, to_capture, to_monitor;
static uint64_t clock_ms = 100000;
static unsigned total;             /* pixels in a line of the input, 0 without a picture */

int test_clock_gettime(clockid_t id, struct timespec *t)
{
	(void)id;
	*t = (struct timespec){ (time_t)(clock_ms / 1000), (long)(clock_ms % 1000) * 1000000 };
	return 0;
}

int test_nanosleep(const struct timespec *t, struct timespec *rem)
{
	(void)t;
	(void)rem;
	return 0;
}

int test_ioctl(int fd, unsigned long request, ...)
{
	assert(fd == -1 && request == I2C_RDWR);
	va_list args;
	va_start(args, request);
	struct i2c_rdwr_ioctl_data *io = va_arg(args, struct i2c_rdwr_ioctl_data *);
	va_end(args);
	struct i2c_msg *m = io->msgs;
	uint8_t reg = m[0].buf[0];
	assert(m[0].addr == 0x38);
	if (fail_88 && io->nmsgs == 1 && selected == 0x60 && reg == 0x88) {
		errno = ETIMEDOUT;
		return -1;
	}
	if (fail_read && io->nmsgs == 2 && reg == 0xf0) {
		errno = EIO;
		return -1;
	}
	if (pos == fail_pos && m[0].len == 129) {
		errno = ETIMEDOUT;
		return -1;
	}
	if (io->nmsgs == 2) {
		uint8_t *out = m[1].buf;
		assert(m[1].flags == I2C_M_RD);
		if (reg == 0xf0) {
			assert(selected == 0x70 && m[1].len == 32 && offset <= 224);
			memcpy(out, (port == PORT_MONITOR ? monitor : sink) + offset, 32);
		} else {
			assert(m[1].len == 1);
			*out = reg == 0xe7 ? 1 : reg == 0xf7 ? 0xa0 : 0;
			if (selected == 0x60 && reg == 0x1a) *out = irq;
			if (selected == 0x60 && reg == 0x35) *out = (uint8_t)(total >> 8);
			if (selected == 0x60 && reg == 0x36) *out = (uint8_t)total;
		}
		return 2;
	}
	assert(io->nmsgs == 1);
	uint8_t val = m[0].buf[1];
	if (selected == 0x60 && reg == 0x47 && val == 0x70) raised++;
	if (selected == 0x60 && reg == 0x47) hpd = val;
	if (selected == 0x60 && reg == 0xa7) to_capture = val;
	if (selected == 0x60 && reg == 0xc7) to_monitor = val;
	if (reg == 0xff) selected = val;
	if (selected == 0x70 && reg == 0xa6) offset = val;
	if (selected == 0x70 && reg == 0xa3 && val >= 0x70) port = (uint8_t)((val - 0x70) / 2);
	if (selected == 0x60 && reg == 0x65) pos = val;
	if (selected == 0x60 && reg == 0x60 && m[0].len == 129) {
		assert(pos == 0 || pos == 128);
		memcpy(published + pos, m[0].buf + 1, 128);
		writes++;
	}
	return 1;
}

static void set_privacy(const char *mode)
{
	FILE *f = fopen(privacy_file, "w");
	assert(f && fputs(mode, f) >= 0 && fclose(f) == 0);
}

int main(int argc, char **argv)
{
	assert(argc == 2);
	FILE *file = fopen(argv[1], "r");
	assert(file);
	for (unsigned i = 0; i < sizeof(sink); i++)
		assert(fscanf(file, "%2hhx", &sink[i]) == 1);
	fclose(file);
	uint8_t expected[256];
	assert(!build_rx_edid(sink, true, NULL, expected, NULL));

	for (int block = 0; block < 2; block++) {
		struct state s = { .mask = 1u << PORT_CAPTURE };
		memset(published, 0, sizeof(published));
		raised = 0;
		fail_pos = block * 128;
		refresh_edid(&s, false);
		assert(s.edid_retry && !raised && hpd == 0x30);

		/* The next poll retries even though the sink has not changed. */
		fail_pos = -1;
		writes = 0;
		poll_edid(&s);
		assert(!s.edid_retry && raised == 1 && hpd == 0x70 && writes == 2);
		assert(!memcmp(expected, published, sizeof(expected)));
		assert(!memcmp(expected, s.rx_edid, sizeof(expected)));
		refresh_edid(&s, false);
		poll_edid(&s);
		assert(raised == 1 && writes == 2);
	}

	/* A write that keeps failing: hot-plug stays low for the first tries, then goes up anyway, so the
	 * computer is not left without a picture, and the poll stops writing. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE };
		raised = 0;
		fail_pos = 0;
		refresh_edid(&s, false);
		for (int i = 1; i < EDID_WRITE_TRIES; i++) {
			assert(s.edid_retry && !raised && hpd == 0x30 && s.edid_write_fails == (unsigned)i);
			poll_edid(&s);
		}
		assert(!s.edid_retry && s.edid_suspect && raised == 1 && hpd == 0x70 && s.edid_write_fails == 0);
		poll_edid(&s);
		assert(raised == 1);

		/* The chip may hold part of it: the next port change writes the same EDID again. */
		fail_pos = -1;
		writes = 0;
		memset(published, 0, sizeof(published));
		refresh_edid(&s, false);
		assert(!s.edid_suspect && raised == 2 && writes == 2);
		assert(!memcmp(expected, published, sizeof(expected)));
		refresh_edid(&s, false);
		assert(raised == 2 && writes == 2);
	}

	/* A forced write (recovery) from a good EDID fails, then the capture chip's EDID cannot be read: the
	 * retry writes the last EDID rather than wait for the capture chip. */
	for (int keeps_failing = 0; keeps_failing < 2; keeps_failing++) {
		struct state s = { .mask = 1u << PORT_CAPTURE };
		refresh_edid(&s, false);
		assert(s.have_rx_edid && !s.edid_retry);
		raised = 0;
		fail_pos = 0;
		refresh_edid(&s, true);
		assert(s.edid_retry && !raised && hpd == 0x30);
		fail_read = 1;
		if (!keeps_failing)
			fail_pos = -1;
		writes = 0;
		memset(published, 0, sizeof(published));
		for (int i = 0; i < 20 && s.edid_retry; i++)
			poll_edid(&s);
		assert(!s.edid_retry && raised == 1 && hpd == 0x70);
		if (!keeps_failing)
			assert(writes == 2 && !memcmp(expected, published, sizeof(expected)));
		fail_read = 0;
		fail_pos = -1;
	}

	/* The capture port goes away while a write is retried: the retry still runs and hot-plug goes up. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE };
		raised = 0;
		fail_pos = 128;
		refresh_edid(&s, false);
		assert(s.edid_retry && !raised);
		s.mask = 1u << PORT_MONITOR;
		fail_pos = -1;
		writes = 0;
		poll_edid(&s);
		assert(!s.edid_retry && raised == 1 && hpd == 0x70 && writes == 2);
	}

	/* Both outputs go away while a write is retried: hot-plug stays low until one comes back. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE };
		raised = 0;
		fail_pos = 0;
		refresh_edid(&s, false);
		assert(s.edid_retry && !raised);
		fail_pos = -1;
		s.mask = 0;
		poll_edid(&s);
		assert(s.edid_retry && !raised && hpd == 0x30);
		s.mask = 1u << PORT_CAPTURE;
		poll_edid(&s);
		assert(!s.edid_retry && raised == 1 && hpd == 0x70);
	}

	/* Both outputs go away, then the capture port comes back with the same EDID: hot-plug goes up again,
	 * also when the capture chip's EDID cannot be read then. */
	for (int unreadable = 0; unreadable < 2; unreadable++) {
		struct state s = { .mask = 1u << PORT_CAPTURE };
		refresh_edid(&s, false);
		raised = 0;
		outputs_changed(&s, 0, true);
		assert(hpd == 0x30 && !raised);
		fail_read = unreadable;
		writes = 0;
		outputs_changed(&s, 1u << PORT_CAPTURE, true);
		assert(hpd == 0x70 && raised == 1 && writes == 2);
		fail_read = 0;
	}

	/* An output comes back while the computer is away: nothing forced, its reconnect starts over. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE };
		refresh_edid(&s, false);
		outputs_changed(&s, 0, false);
		raised = 0;
		writes = 0;
		outputs_changed(&s, 1u << PORT_CAPTURE, false);
		assert(!raised && !writes && hpd == 0x30);
	}

	/* An output comes back and the capture chip's EDID has no HDMI block (so no EDID can be built from
	 * it): the last EDID is written, hot-plug goes up. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE };
		refresh_edid(&s, false);
		outputs_changed(&s, 0, true);
		uint8_t saved[256];
		memcpy(saved, sink, sizeof(saved));
		int oui = -1;
		for (int i = 128; i < 253; i++)
			if (sink[i] == 0x03 && sink[i + 1] == 0x0c && sink[i + 2] == 0x00)
				oui = i;
		assert(oui > 0);
		sink[oui] = 0x04;
		sink[255]--;
		raised = 0;
		writes = 0;
		memset(published, 0, sizeof(published));
		outputs_changed(&s, 1u << PORT_CAPTURE, true);
		assert(s.edid_failing && raised == 1 && writes == 2 && hpd == 0x70);
		assert(!memcmp(expected, published, sizeof(expected)));
		memcpy(sink, saved, sizeof(saved));
	}

	/* A failure after hot-plug went up: the EDID is in place, so no new pulse and no retry. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE };
		raised = 0;
		writes = 0;
		fail_88 = 1;
		refresh_edid(&s, false);
		assert(!s.edid_retry && s.have_rx_edid && raised == 1 && writes == 2 && s.edid_write_fails == 0);
		poll_edid(&s);
		refresh_edid(&s, false);
		assert(raised == 1 && writes == 2);
		fail_88 = 0;
	}

	/* What reaches the computer with a monitor on the output: only what that monitor takes. The EDIDs
	 * made with and without 4K30, and nothing faster, stand for the monitors, with an identity of their own. */
	for (int k4 = 0; k4 < 2; k4++) {
		struct state s = { .mask = 1u << PORT_CAPTURE | 1u << PORT_MONITOR };
		assert(!build_rx_edid(sink, k4, sink, monitor, NULL));
		monitor[8] ^= 0x15;
		edid_checksum(monitor);
		assert(sink_takes_4k30(monitor, 2) == k4 && !build_rx_edid(sink, k4, monitor, expected, NULL));
		memset(published, 0, sizeof(published));
		refresh_edid(&s, false);
		assert(!memcmp(published + 128, expected + 128, 128) && published[8] == monitor[8]);
		assert(block_sum_ok(published) && sink_takes_4k30(published, 2) == k4);
		struct cea c;
		cea_parse(published + 128, &c);
		assert(!sink_takes_1080p120(&c) && !sink_takes_4k60_420(&c));

		/* It is unplugged: the capture chip's modes again, and back when it returns. */
		s.mask = 1u << PORT_CAPTURE;
		refresh_edid(&s, false);
		cea_parse(published + 128, &c);
		assert(sink_takes_4k30(published, 2) && sink_takes_1080p120(&c));
		s.mask |= 1u << PORT_MONITOR;
		refresh_edid(&s, false);
		assert(!memcmp(published + 128, expected + 128, 128));
	}

	/* A monitor whose EDID cannot be used might be of 1080p: no 4K. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE | 1u << PORT_MONITOR };
		memset(monitor, 0, sizeof(monitor));
		refresh_edid(&s, false);
		assert(block_sum_ok(published) && !sink_takes_4k30(published, 2));
	}

	/* Another mode of the computer: the capture chip has it at once, the monitor after a time without a signal that it
	 * cannot miss, however soon the input is back. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE | 1u << PORT_MONITOR };
		privacy_file = "/nonexistent";
		watch_path = NULL;
		tx_all_off();
		clock_ms += 60000;
		total = 4400;
		assert(update_outputs(&s) && to_capture == 0x3b && to_monitor == 0x3b); /* off for long: no wait */
		for (int change = 0; change < 3; change++) {
			irq = 0x20;
			assert(handle_irq() && to_capture == 0x1b && to_monitor == 0x1b);
			irq = 0;
			for (int ms = 0; ms < MONITOR_OFF_MS; ms += 400) {
				/* a second interrupt while it is off does not start the time again */
				assert(update_outputs(&s) && to_capture == 0x3b && to_monitor == 0x1b);
				if (ms == 800) {
					irq = 0x20;
					assert(handle_irq());
					irq = 0;
				}
				clock_ms += 400;
			}
			assert(update_outputs(&s) && to_monitor == 0x3b);
			clock_ms += 500;
			assert(update_outputs(&s) && to_monitor == 0x3b);
		}
		total = 0;                       /* no picture for longer than that: it is back at once */
		assert(!update_outputs(&s) && to_monitor == 0x1b);
		clock_ms += 5000;
		total = 4400;
		assert(update_outputs(&s) && to_monitor == 0x3b);
		s.mask = 1u << PORT_CAPTURE;     /* unplugged, and never on without a monitor */
		clock_ms += 60000;
		assert(update_outputs(&s) && to_capture == 0x3b && to_monitor == 0x1b);
	}

	/* The time off in numbers of its own: shorter, and a monitor misses it. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE | 1u << PORT_MONITOR };
		clock_ms += 60000;
		assert(update_outputs(&s) && to_monitor == 0x3b);
		tx_all_off();
		clock_ms += 1900;
		assert(update_outputs(&s) && to_monitor == 0x1b);
		clock_ms += 200;
		assert(update_outputs(&s) && to_monitor == 0x3b);
	}

	/* Privacy closes the monitor's output at once, whether it was on or waiting, and no time opens it. The capture
	 * chip keeps its picture. Mode 2 is closed always, mode 3 while a process holds the socket. */
	{
		struct state s = { .mask = 1u << PORT_CAPTURE | 1u << PORT_MONITOR };
		char dir[] = "/tmp/lt86102d-test-XXXXXX", file_path[64];
		struct sockaddr_un a = { .sun_family = AF_UNIX };
		assert(mkdtemp(dir));
		snprintf(file_path, sizeof(file_path), "%s/privacy", dir);
		snprintf(a.sun_path, sizeof(a.sun_path), "%s/sock", dir);
		privacy_file = file_path;
		watch_path = a.sun_path;
		for (int mode = 2; mode <= 3; mode++) {
			int fd = -1;
			set_privacy(mode == 2 ? "0" : "3");
			clock_ms += 60000;
			assert(update_outputs(&s) && to_monitor == 0x3b);
			if (mode == 2) {
				set_privacy("2");
			} else {
				fd = socket(AF_UNIX, SOCK_STREAM, 0);
				assert(fd >= 0 && bind(fd, (struct sockaddr *)&a, sizeof(a)) == 0);
			}
			assert(update_outputs(&s) && to_capture == 0x3b && to_monitor == 0x1b);
			irq = 0x20;                  /* the computer changes its mode meanwhile */
			assert(handle_irq());
			irq = 0;
			for (int ms = 0; ms < 60000; ms += 500) {
				assert(update_outputs(&s) && to_capture == 0x3b && to_monitor == 0x1b);
				clock_ms += 500;
			}
			if (mode == 2)
				set_privacy("0");
			else
				close(fd);
			assert(update_outputs(&s) && to_monitor == 0x3b);
		}
		unlink(a.sun_path);
		unlink(file_path);
		rmdir(dir);
		privacy_file = "/nonexistent";
		watch_path = NULL;
	}
	puts("PASS EDID write failures: retry, limit, cache fallback, port gone, late failure; a monitor on the output; its time off at another mode; privacy");
	return 0;
}
