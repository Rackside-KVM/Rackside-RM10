/* Emulate the splitter, never open real GPIO, I2C or video devices. */
#define LT86102D_TEST
#define ioctl test_ioctl
#define nanosleep test_nanosleep
#include "../lt86102d.c"
#undef ioctl
#undef nanosleep
#include <assert.h>

static uint8_t sink[256], published[256], selected, offset, pos;
static int writes, fail_pos = -1, raised;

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
	if (pos == fail_pos && m[0].len == 129) {
		errno = ETIMEDOUT;
		return -1;
	}
	if (io->nmsgs == 2) {
		uint8_t *out = m[1].buf;
		assert(m[1].flags == I2C_M_RD);
		if (reg == 0xf0) {
			assert(selected == 0x70 && m[1].len == 32 && offset <= 224);
			memcpy(out, sink + offset, 32);
		} else {
			assert(m[1].len == 1);
			*out = reg == 0xe7 ? 1 : reg == 0xf7 ? 0xa0 : 0;
		}
		return 2;
	}
	assert(io->nmsgs == 1);
	uint8_t val = m[0].buf[1];
	if (selected == 0x60 && reg == 0x47 && val == 0x70) raised++;
	if (reg == 0xff) selected = val;
	if (selected == 0x70 && reg == 0xa6) offset = val;
	if (selected == 0x60 && reg == 0x65) pos = val;
	if (selected == 0x60 && reg == 0x60 && m[0].len == 129) {
		assert(pos == 0 || pos == 128);
		memcpy(published + pos, m[0].buf + 1, 128);
		writes++;
	}
	return 1;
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
		assert(!s.have_rx_edid && !raised);

		/* The next poll retries even though the sink has not changed. */
		fail_pos = -1;
		writes = 0;
		refresh_edid(&s, false);
		assert(s.have_rx_edid && raised == 1 && writes == 2);
		assert(!memcmp(expected, published, sizeof(expected)));
		assert(!memcmp(expected, s.rx_edid, sizeof(expected)));
		refresh_edid(&s, false);
		assert(raised == 1 && writes == 2);
	}
	puts("PASS first and second EDID write failures, retry, unchanged EDID");
	return 0;
}
