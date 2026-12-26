// The mark in the last line of each buffer: a frame is whole only when that line arrived. capture.c as it is, with
// this file playing the driver. Only on arm64, where the marks are (elsewhere the timings decide alone)
#include <stdio.h>
#include <pthread.h>
#include <sys/ioctl.h>
__attribute__((noipa)) int driver(unsigned long req, void *arg);
#define ioctl(x_fd, x_req, x_arg) ((void)(x_fd), driver(x_req, x_arg))
#include "libs/capture.c"
#undef ioctl

#define W 1920
#define H 1080

static int failures;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "%d: %s\n", __LINE__, #c); failures++; } } while (0)

static us_capture_hwbuf_s buf;
static uint queued;

int driver(unsigned long req, void *arg) {
	(void)arg;
	queued += ((u32)req == (u32)VIDIOC_QBUF);
	return 0;
}

static void lines(uint from, uint to, u8 value) { // What the DMA does
	memset(buf.raw.data + from * W, value, (to - from) * W);
	us_dcache_flush(buf.raw.data + from * W, (to - from) * W);
}

static void *rest_of_the_frame(void *arg) { // Its last lines, when their time comes
	(void)arg;
	us_sleep_until_monotonic(buf.filled_ts);
	lines(H / 2, H, 50);
	return NULL;
}

static void next_frame(us_capture_s *cap) { // Back to the driver, and handed over again as its first lines arrive
	CHECK(_capture_queue_buffer(cap, &buf.buf) == 0);
	atomic_store(&buf.whole, false);
	atomic_store(&buf.missed, false);
	buf.raw.grab_begin_ts = us_get_now_monotonic();
	buf.filled_ts = buf.raw.grab_begin_ts + cap->run->fill_time;
}

int main(void) {
	us_g_log_level = 0;
	us_capture_s *const cap = us_capture_init();
	us_capture_runtime_s *const run = cap->run;
	cap->io_method = V4L2_MEMORY_MMAP;
	run->width = run->stride = W;
	run->height = H;
	run->format = V4L2_PIX_FMT_NV12;
	run->fill_time = 0.004;
	run->bufs = &buf;
	run->n_bufs = 1;
	US_A(buf.raw.data = aligned_alloc(4096, 4096 * 1024));

	next_frame(cap); // All of it arrives, whatever its colour
	lines(0, H, 0);
	CHECK(us_capture_hwbuf_wait_filled(cap, &buf));
	CHECK(us_capture_hwbuf_was_there(cap, &buf, buf.raw.grab_begin_ts, buf.filled_ts + 0.001));
	CHECK(!us_capture_hwbuf_was_there(cap, &buf, buf.raw.grab_begin_ts, buf.filled_ts - 0.001)); // Read too early

	next_frame(cap); // The source stops in the middle
	lines(0, H / 2, 200);
	CHECK(!us_capture_hwbuf_wait_filled(cap, &buf));
	CHECK(!us_capture_hwbuf_wait_filled(cap, &buf)); // For each one that waits
	CHECK(!us_capture_hwbuf_was_there(cap, &buf, buf.raw.grab_begin_ts, buf.filled_ts + 0.001));
	CHECK(atomic_load(&run->never_whole) == 1); // One frame

	next_frame(cap); // And comes back
	lines(0, H, 200);
	CHECK(us_capture_hwbuf_wait_filled(cap, &buf));
	CHECK(atomic_load(&run->never_whole) == 0);

	next_frame(cap); // Nobody wants this one: it is released while it arrives
	pthread_t dma;
	US_A(!pthread_create(&dma, NULL, rest_of_the_frame, NULL));
	CHECK(us_capture_hwbuf_release(cap, &buf) == 0);
	US_A(!pthread_join(dma, NULL));
	atomic_store(&buf.whole, false); // And of the next one, only half comes
	atomic_store(&buf.missed, false);
	buf.filled_ts = us_get_now_monotonic();
	lines(0, H / 2, 100);
	CHECK(!us_capture_hwbuf_wait_filled(cap, &buf));

	next_frame(cap);
	lines(0, H, 200);
	CHECK(us_capture_hwbuf_wait_filled(cap, &buf));

	for (uint i = 0; i < _MARK_PATIENCE; ++i) { // Marks that nobody ever erases: the timings again, not a black screen
		next_frame(cap);
		CHECK(!us_capture_hwbuf_wait_filled(cap, &buf));
	}
	next_frame(cap);
	CHECK(us_capture_hwbuf_wait_filled(cap, &buf));
	CHECK(queued == 7 + _MARK_PATIENCE);

	free(buf.raw.data);
	run->bufs = NULL;
	run->n_bufs = 0;
	us_capture_destroy(cap);
	printf("%s\n", failures ? "FAIL" : "PASS");
	return failures != 0;
}
