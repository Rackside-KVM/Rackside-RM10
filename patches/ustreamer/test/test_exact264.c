// The frames that ustreamer writes itself, with exact pixels (patches/ustreamer 0013). Writes a stream, first picture
// and all, and what a viewer must see of it; another decoder says whether it does:
//
//   test_exact264 out.h264 out.nv12 [seed]
//   ffmpeg -i out.h264 -fps_mode passthrough -pix_fmt nv12 -f rawvideo - | cmp - out.nv12
//
// Without a seed: the changes a screen has, one after the other. With one: a picture of any size and changes of any
// kind, an encoder that is not exact, frames that are given up. The stream has to be the same, byte by byte, with
// NEON and without it (-U__ARM_NEON).

#include "libs/exact264.h"
#include "fake264.h"

// Not multiples of 16: the last macroblocks are cut
#define W 374
#define H 214
#define MBW ((W + 15) / 16)
#define MBH ((H + 15) / 16)
#define SIZE (W * H * 3 / 2)

#define CHECK(x) { if (!(x)) { fprintf(stderr, "line %d, frame %d: %s\n", __LINE__, frame, #x); _Exit(1); } }

static int frame;

static int off(const us_exact264_s *ex, const u8 *pic) { // The most that the viewer's picture is away from this one
	int most = 0;
	for (int y = 0; y < H * 3 / 2; ++y) for (int x = 0; x < W; ++x) {
		const int line = (y < H ? y : MBH * 16 + y - H);
		const int d = abs(pic[y * W + x] - ex->ref[line * MBW * 16 + x]);
		most = (d > most ? d : most);
	}
	return most;
}

// What the encoder does with this stream makes it one that cannot be continued here
static void refuses(void) {
	static u8 pic[SIZE];
	us_frame_s packet = {0}, raw = {.width = W, .height = H, .stride = W, .format = V4L2_PIX_FMT_NV12, .used = SIZE, .data = pic};
	us_exact264_s *ex = us_exact264_init();
	for (int what = 0; what < 12; ++what) {
		fake_s e = fake_init(W, H, 16, 16);
		*(bool *[]){
			&e.cabac, &e.more_order, &e.groups, &e.two_refs, &e.two_refs_b, &e.weights, &e.no_filter_control,
			&e.constrained, &e.redundant, &e.unreferenced, &(bool){0}, &(bool){0}}[what] = true;
		frame = -what;
		fake_encode(&e, &packet, NULL, true);
		us_exact264_follow(ex, &packet);
		CHECK(us_exact264_can(ex, &raw) == (what >= 10));
		raw.width -= 2; // The same macroblocks, but not the size that the viewers are told
		CHECK(!us_exact264_can(ex, &raw));
		raw.width += 2; raw.height -= 2;
		CHECK(!us_exact264_can(ex, &raw));
		raw.height += 2;
		free(e.out);
	}
	for (uz size = 0; size + 1 < packet.used; ++size) { // One that is cut short says nothing it does not have
		us_exact264_follow(ex, &(us_frame_s){.data = packet.data, .used = size});
	}
	us_exact264_follow(ex, &(us_frame_s){.data = packet.data, .used = 9});
	CHECK(!us_exact264_can(ex, &raw));
	us_exact264_destroy(ex); free(packet.data);
}

static uz write_frame(us_exact264_s *ex, const us_frame_s *raw, us_frame_s *dest, uz budget) {
	us_exact264_begin(ex, dest, budget);
	us_exact264_add(ex, raw, 0, raw->height);
	us_exact264_end(ex, dest);
	return dest->used;
}

// What is sent, when and at what cost, in single frames
static void decides(void) {
	enum { STRIDE = W + 26, ALL = STRIDE * H * 3 / 2 };
	static u8 pic[ALL], view[SIZE], before[SIZE];
	us_frame_s packet = {0}, dest = {0};
	us_frame_s raw = {.width = W, .height = H, .stride = STRIDE, .format = V4L2_PIX_FMT_NV12, .used = ALL, .data = pic};
	us_exact264_s *ex = us_exact264_init();
	fake_s e = fake_init(W, H, 16, 16);
	fake_encode(&e, &packet, NULL, true);
	us_exact264_follow(ex, &packet);
	for (int y = 0; y < H * 3 / 2; ++y) for (int x = 0; x < STRIDE; ++x) pic[y * STRIDE + x] = (x < W ? 100 + (x / 16 + y / 16) % 2 * 60 : (int)rnd());
	us_exact264_take(ex, &raw);

#	define WRITE(budget) write_frame(ex, &raw, &dest, budget)
#	define PLANE(x0, y0, w, h, by) \
		for (int y = y0; y < (y0) + (h); ++y) for (int x = x0; x < (x0) + (w); ++x) pic[y * STRIDE + x] += (by);
#	define OFF() ({ \
		for (int y = 0; y < H * 3 / 2; ++y) memcpy(view + y * W, pic + y * STRIDE, W); \
		off(ex, view); })
	frame = 1000;
	WRITE(SIZE * 2);
	CHECK(OFF() == 0 && WRITE(SIZE * 2) < 20); // All of it, and then nothing; and what is after the lines is not the picture

	// With nothing to spare only a change goes, at once: pixels that are far off, or a whole block a little
	frame = 1001; PLANE(0, 0, W, H, 1); PLANE(0, H, W, H / 2, 3);
	CHECK(WRITE(0) < 20 && OFF() == 3);
	frame = 1002; PLANE(0, 0, W, H, -1); PLANE(0, H, W, H / 2, -3);
	CHECK(WRITE(0) < 20 && OFF() == 0);
	frame = 1003; PLANE(32, 32, 16, 16, 2);
	CHECK(WRITE(0) > 20 && OFF() <= 1);
	frame = 1004; PLANE(64, H + 32, 16, 8, 4);
	CHECK(WRITE(0) > 20 && OFF() <= 1);
	frame = 1005; pic[70 * STRIDE + 70] += 5;
	CHECK(WRITE(0) > 380 && OFF() <= 1);

	// A plain area costs nearly nothing. What is nearly plain is sent as plain, one level away at most, and it is exact
	// in the next frame, without waiting for it to settle
	frame = 1006;
	for (int y = 64; y < 192; ++y) memset(pic + y * STRIDE + 64, 200, 128);
	for (int y = 32; y < 96; ++y) memset(pic + (H + y) * STRIDE + 64, 90, 128);
	CHECK(WRITE(0) < 64 / 4 * 390 && OFF() <= 1);
	for (int n = 0; n < 3; ++n) WRITE(SIZE * 2);
	CHECK(OFF() == 0);
	frame = 1007;
	for (int y = 64; y < 192; ++y) for (int x = 64; x < 192; ++x) pic[y * STRIDE + x] = 60 + (rnd() % 8 == 0);
	WRITE(0);
	CHECK(OFF() == 1);
	WRITE(30000);
	CHECK(OFF() == 0);
	frame = 1008;
	for (int y = 64; y < 192; ++y) for (int x = 64; x < 192; ++x) pic[y * STRIDE + x] = 160 + rnd() % 5;
	CHECK(WRITE(0) > 64 * 384 && OFF() == 0); // Not plain

	// Noise that never ends: every block has its turn
	frame = 1009;
	for (int y = 0; y < H * 3 / 2; ++y) memcpy(before + y * W, pic + y * STRIDE, W);
	static bool sent[MBW * MBH];
	int left = MBW * MBH;
	for (int n = 0; n < 400 && left > 0; ++n) {
		for (int y = 0; y < H * 3 / 2; ++y) for (int x = 0; x < W; ++x) pic[y * STRIDE + x] = before[y * W + x] + rnd() % 3;
		CHECK(WRITE(30000) < 30000 / 8 + 800);
		for (int mb = 0; mb < MBW * MBH; ++mb) {
			const int x = mb % MBW * 16, y = mb / MBW * 16;
			if (!sent[mb] && ex->ref[y * MBW * 16 + x + 3] != before[y * W + x + 3]) { sent[mb] = true; --left; }
		}
	}
	CHECK(left == 0);
	us_exact264_destroy(ex); free(packet.data); free(dest.data); free(e.out);
}

static int screen(FILE *stream, FILE *seen) {
	static u8 pic[SIZE], shown[SIZE];
	us_frame_s packet = {0}, dest = {0};
	fake_s e = fake_init(W, H, 16, 16);
	us_frame_s raw = {.width = W, .height = H, .stride = W, .format = V4L2_PIX_FMT_NV12, .used = SIZE, .data = shown};
	us_exact264_s *ex = us_exact264_init();
	for (int i = 0; i < SIZE; ++i) pic[i] = rnd();
	CHECK(!us_exact264_can(ex, &raw)); // No stream yet

#	define PHASE 80
	uz idle = 0, noisy = 0;
	int waits = 0;
	for (frame = 0; frame < 9 * PHASE; ++frame) {
		const int phase = frame / PHASE; // Something else changes in each, and then nothing
		const int at = frame % PHASE;
		const bool moves = (at < (phase == 8 ? PHASE : 25));
		if (moves) switch (phase) {
			case 0: case 5: // A block that moves, all values
				for (int y = 0; y < 30; ++y) for (int x = 0; x < 34; ++x) pic[(at * 3 + y) * W + at * 7 + x] = rnd();
				break;
			case 1: // Plain areas, that continue one another
				memset(pic + W * (at * 8), frame * 9, W * 8);
				memset(pic + W * H + W * (at * 4), frame * 5, W * 4);
				break;
			case 2: // Start codes everywhere
				for (int n = 0; n < 40; ++n) pic[rnd() % SIZE] = rnd() % 4;
				memset(pic + W * (at * 6), 0, W * 6);
				break;
			case 3: // The last lines and columns
				for (int y = 0; y < H; ++y) pic[y * W + W - 1 - rnd() % 6] = rnd();
				for (int x = 0; x < W; ++x) pic[(H - 1 - rnd() % 6) * W + x] = rnd();
				break;
			case 4: // Columns, to be continued downwards, and then sideways
				for (int y = 0; y < H * 3 / 2; ++y) for (int x = 0; x < W; ++x)
					pic[y * W + x] = (frame & 1 ? x / 2 * 5 : y / 2 * 3) % 256;
				break;
			case 6: // A difference that is as small as noise, once
				if (at == 0) for (int i = 0; i < SIZE; i += 97) pic[i] ^= 1;
				break;
			case 7: case 8: // Noise, over a picture where nothing continues its neighbour
				if (at == 0) for (int i = 0; i < SIZE; ++i) pic[i] = 20 + rnd() % 200;
				break;
		}
		memcpy(shown, pic, SIZE);
		const bool dithers = (phase == 7 && moves);
		if (dithers) for (int i = 0; i < SIZE; ++i) {
			const int v = pic[i] + (int)(rnd() % 3) - 1;
			shown[i] = (v < 0 ? 0 : v > 255 ? 255 : v);
		}
		if (phase == 8 && at % 10 > 1) for (int i = 0; i < SIZE; ++i) { // All at once, and again and again
			shown[i] += (i < W * H ? 1 : 3);
		}

		if (frame == 0 || frame == 200 || frame == 485) {
			fake_encode(&e, &packet, shown, true);
			us_exact264_follow(ex, &packet);
			CHECK(us_exact264_can(ex, &raw));
			us_exact264_take(ex, &raw);
			fwrite(packet.data, 1, packet.used, stream);
			fwrite(shown, 1, SIZE, seen);
			continue;
		}
		const uz budget = (phase % 2 ? 12000 : 60000);
		us_exact264_begin(ex, &dest, budget);
		const int strip = (frame % 3 ? 48 : H); // As the lines arrive, or all at once
		for (int y = 0; y < H; y += strip) us_exact264_add(ex, &raw, y, (y + strip < H ? y + strip : H));
		us_exact264_end(ex, &dest);
		CHECK(dest.used <= dest.allocated && fake_goes_on(&e, &dest));
		fwrite(dest.data, 1, dest.used, stream);
		for (int y = 0; y < H * 3 / 2; ++y) fwrite(ex->ref + (y < H ? y : MBH * 16 + y - H) * MBW * 16, 1, W, seen);

		CHECK(off(ex, shown) <= US_EXACT264_NOISE_MOST); // Never more than noise away
		if ((dithers || phase == 8) && at > 12) { // Noise alone: a part of the budget, but not nothing
			CHECK(dest.used < budget / 8 + 800);
			// It goes from the top to the bottom: a frame may find nothing left below, but not the next one
			waits = (dest.used > 390 || off(ex, shown) == 0 ? 0 : waits + 1);
			CHECK(waits < 2);
			noisy = (dest.used > noisy ? dest.used : noisy);
		}
		if (at >= 75 && phase != 8) {
			CHECK(off(ex, shown) == 0);
			idle = (dest.used > idle ? dest.used : idle);
		}
	}
	CHECK(idle > 0 && idle < 20); // Nothing moves: nothing to say
	us_exact264_destroy(ex); free(packet.data); free(dest.data); free(e.out);
	printf("%d frames written; a still one takes %zu bytes, a noisy one up to %zu\n", frame, idle, noisy);
	return 0;
}

static void change(u8 *pic, int w, int h) { // Some rectangles of something
	const uint kind = rnd() % 12, count = 1 + rnd() % 6;
	for (uint n = 0; n < count; ++n) {
		const int left = rnd() % w & ~1, top = rnd() % h;
		int cols = 1 + rnd() % (w - left), lines = 1 + rnd() % (h - top);
		if (rnd() % 2) { cols = (cols > 40 ? 40 : cols); lines = (lines > 40 ? 40 : lines); }
		const u8 value = rnd();
		for (int plane = 1; plane <= 2; ++plane) for (int y = top / plane; y < (top + lines) / plane; ++y) for (int x = left; x < left + cols; ++x) {
			u8 *const at = &pic[((plane == 2 ? h : 0) + y) * w + x];
			switch (kind) {
				case 0: *at = rnd(); break;
				case 1: case 2: *at = value + (plane - 1) * (x & 1) * 30; break;
				case 3: *at = x / 2 * 3; break;
				case 4: *at = y * 5; break;
				case 5: *at = 0; break;
				case 6: *at = rnd() % 2; break;
				case 7: *at += 1; break;
				case 8: *at = (x % 3 == 2 ? rnd() % 4 : 0); break;
				case 9: *at = value + rnd() % 2; break;
			}
		}
	}
}

static int anything(FILE *stream, FILE *seen, uint seed) {
	rnd_state = seed * 2654435761u + 1;
	for (int i = 0; i < 10; ++i) rnd();
	const int w = 16 + rnd() % 180 * 2, h = 16 + rnd() % 130 * 2, stride = w + rnd() % 3 * (rnd() % 40) * 2;
	const uz size = (uz)w * h * 3 / 2;
	fake_s e = fake_init(w, h, 4 + rnd() % 13, 4 + rnd() % 13);
	u8 *pic = malloc(size), *viewer = malloc(size), *shown = malloc((uz)stride * h * 3 / 2);
	us_frame_s packet = {0}, dest = {0};
	us_frame_s raw = {.width = w, .height = h, .stride = stride, .format = V4L2_PIX_FMT_NV12, .used = (uz)stride * h * 3 / 2, .data = shown};
	us_exact264_s *ex = us_exact264_init();
	for (uz i = 0; i < size; ++i) pic[i] = (seed & 1 ? rnd() : 128);
	bool on = false, sent = false;
	int ours = 0, given_up = 0;
	for (frame = 0; frame < 60; ++frame) {
		change(pic, w, h);
		const int noise = (rnd() % 3 == 0 ? 2 : 0);
		for (int y = 0; y < h * 3 / 2; ++y) for (int x = 0; x < stride; ++x) {
			const int v = (x < w ? pic[y * w + x] + (int)(rnd() % (noise * 2 + 1)) - noise : (int)(rnd() & 255));
			shown[y * stride + x] = (v < 0 ? 0 : v > 255 ? 255 : v);
		}
		if (on && rnd() % 8) {
			us_exact264_begin(ex, &dest, (uz[]){0, 391, 2000, 20000, 1u << 30}[rnd() % 5]);
			const int strip = (rnd() % 2 ? h : 16 * (1 + (int)(rnd() % 4)));
			bool whole = true;
			for (int y = 0; whole && y < h; y += strip) {
				us_exact264_add(ex, &raw, y, (y + strip < h ? y + strip : h));
				whole = (rnd() % 25 != 0);
			}
			on = whole;
			if (whole) {
				us_exact264_end(ex, &dest);
				CHECK(dest.used <= dest.allocated && fake_goes_on(&e, &dest));
				fwrite(dest.data, 1, dest.used, stream);
				for (int y = 0; y < h * 3 / 2; ++y) for (int x = 0; x < w; ++x) {
					if (!(ex->state[(y < h ? y / 16 : (y - h) / 8) * e.mbw + x / 16] & 1)) continue; // Still the encoder's
					u8 *const at = &viewer[y * w + x];
					*at = ex->ref[(y < h ? y : e.mbh * 16 + y - h) * e.mbw * 16 + x];
					CHECK(abs(*at - shown[y * stride + x]) <= US_EXACT264_NOISE_MOST);
				}
				fwrite(viewer, 1, size, seen);
				sent = true;
				++ours;
				continue;
			}
			++given_up;
		}
		for (uz i = 0; i < size; ++i) { // It is not exact
			const int v = shown[i / w * stride + i % w] + (int)(rnd() % 21) - 10;
			viewer[i] = (v < 0 ? 0 : v > 255 ? 255 : v);
		}
		fake_encode(&e, &packet, viewer, (frame == 0 || sent || rnd() % 5 == 0));
		sent = false;
		fwrite(packet.data, 1, packet.used, stream);
		fwrite(viewer, 1, size, seen);
		us_exact264_follow(ex, &packet);
		CHECK(us_exact264_can(ex, &raw));
		us_exact264_take(ex, &raw);
		on = true;
	}
	us_exact264_destroy(ex); free(packet.data); free(dest.data); free(e.out); free(pic); free(viewer); free(shown);
	printf("%dx%d, stride %d, %d and %d bits: %d frames written, %d given up\n", w, h, stride, e.num_bits, e.poc_bits, ours, given_up);
	return 0;
}

int main(int argc, char **argv) {
	if (argc != 3 && argc != 4) return 2;
	FILE *stream = fopen(argv[1], "wb"), *seen = fopen(argv[2], "wb");
	if (!stream || !seen) return 2;
	refuses();
	decides();
	const int retval = (argc == 4 ? anything(stream, seen, atoi(argv[3])) : screen(stream, seen));
	return (fclose(stream) || fclose(seen) ? 1 : retval);
}
