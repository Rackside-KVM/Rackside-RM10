// The frames that ustreamer writes itself, with exact pixels (patches/ustreamer 0013). Writes a stream, first picture
// and all, and what a viewer must see of it; another decoder says whether it does:
//
//   test_exact264 out.h264 out.nv12
//   ffmpeg -i out.h264 -fps_mode passthrough -pix_fmt nv12 -f rawvideo - | cmp - out.nv12
//
// The stream has to be the same, byte by byte, with NEON and without it (-U__ARM_NEON).

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <linux/videodev2.h>

#include "libs/exact264.h"

// Not multiples of 16: the last macroblocks are cut
#define W 374
#define H 214
#define MBW ((W + 15) / 16)
#define MBH ((H + 15) / 16)
#define SIZE (W * H * 3 / 2)

#define CHECK(x) { if (!(x)) { printf("line %d, frame %d: %s\n", __LINE__, frame, #x); return 1; } }

static u8 out[1 << 21];
static uz used;
static uint acc, bits;
static int frame;

static u32 rnd(void) {
	static u32 s = 2463534242u;
	s ^= s << 13; s ^= s >> 17; s ^= s << 5;
	return s;
}

static void bit(uint value) {
	acc = (acc << 1) | (value & 1);
	if (++bits == 8) { out[used++] = acc; acc = bits = 0; }
}

static void put(u32 value, int count) { while (count-- > 0) bit(value >> count); }

static void ue(u32 value) {
	int n = 0;
	while ((value + 1) >> (n + 1)) ++n;
	put(0, n); put(value + 1, n + 1);
}

static void align(void) { while (bits) bit(0); }

// The bytes of a NAL from @from, with the ones that keep start codes away, at the end of @packet
static void nal(us_frame_s *packet, uz from) {
	int zeros = 0;
	memcpy(packet->data + packet->used, "\0\0\0\1", 4); packet->used += 4;
	for (uz i = from; i < used; ++i) {
		if (zeros >= 2 && out[i] <= 3) { packet->data[packet->used++] = 3; zeros = 0; }
		packet->data[packet->used++] = out[i];
		zeros = (out[i] ? 0 : zeros + 1);
	}
	used = from;
}

// A keyframe of the picture as it is, like an encoder that had no limit
static void keyframe(us_frame_s *packet, const u8 *pic) {
	packet->used = used = 0;
	put(0x67, 8); put(66, 8); put(0xC0, 8); put(40, 8);
	ue(0); ue(12); ue(0); ue(12); ue(1); bit(0); ue(MBW - 1); ue(MBH - 1); bit(1); bit(1);
	bit(1); ue(0); ue((MBW * 16 - W) / 2); ue(0); ue((MBH * 16 - H) / 2); bit(0); bit(1); align();
	nal(packet, 0);
	put(0x68, 8); ue(0); ue(0); bit(0); bit(0); ue(0); ue(0); ue(0); bit(0); put(0, 2);
	ue(0); ue(0); ue(0); bit(1); bit(0); bit(0); bit(1); align();
	nal(packet, 0);
	put(0x65, 8); ue(0); ue(7); ue(0); put(0, 16); ue(0); put(0, 16); put(0, 2); ue(0); ue(1);
#	define AT(x, y) ((y) >= H ? H - 1 : (y)) * W + ((x) >= W ? W - 1 : (x))
#	define AT_UV(x, y) W * H + ((y) >= H / 2 ? H / 2 - 1 : (y)) * W + ((x) >= W / 2 ? W / 2 - 1 : (x)) * 2
	for (int my = 0; my < MBH; ++my) for (int mx = 0; mx < MBW; ++mx) {
		ue(25); align();
		for (int y = 0; y < 16; ++y) for (int x = 0; x < 16; ++x) out[used++] = pic[AT(mx * 16 + x, my * 16 + y)];
		for (int c = 0; c < 2; ++c) for (int y = 0; y < 8; ++y) for (int x = 0; x < 8; ++x)
			out[used++] = pic[AT_UV(mx * 8 + x, my * 8 + y) + c];
	}
	bit(1); align();
	nal(packet, 0);
}

static int off(const us_exact264_s *ex, const u8 *pic) { // The most that the viewer's picture is away from this one
	int most = 0;
	for (int y = 0; y < H * 3 / 2; ++y) for (int x = 0; x < W; ++x) {
		const int line = (y < H ? y : MBH * 16 + y - H);
		const int d = abs(pic[y * W + x] - ex->ref[line * MBW * 16 + x]);
		most = (d > most ? d : most);
	}
	return most;
}

int main(int argc, char **argv) {
	if (argc != 3) return 2;
	FILE *stream = fopen(argv[1], "wb"), *seen = fopen(argv[2], "wb");
	if (!stream || !seen) return 2;
	static u8 pic[SIZE], shown[SIZE];
	us_frame_s packet = {.data = malloc(1 << 21)}, dest = {0};
	us_frame_s raw = {.width = W, .height = H, .stride = W, .format = V4L2_PIX_FMT_NV12, .used = SIZE, .data = shown};
	us_exact264_s *ex = us_exact264_init();
	for (int i = 0; i < SIZE; ++i) pic[i] = rnd();
	CHECK(!us_exact264_can(ex, &raw)); // No stream yet

	uz idle = 0, noisy = 0;
	for (frame = 0; frame < 400; ++frame) {
		const int phase = frame / 50; // Something else changes in each, for 25 frames
		const bool moves = (frame % 50 < 25);
		if (moves) switch (phase) {
			case 0: case 5: // A block that moves, all values
				for (int y = 0; y < 30; ++y) for (int x = 0; x < 34; ++x) pic[(frame % 50 * 3 + y) * W + frame % 50 * 7 + x] = rnd();
				break;
			case 1: // Plain areas, that continue one another
				memset(pic + W * (frame % 25 * 8), frame * 9, W * 8);
				memset(pic + W * H + W * (frame % 25 * 4), frame * 5, W * 4);
				break;
			case 2: // Start codes everywhere
				for (int n = 0; n < 40; ++n) pic[rnd() % SIZE] = rnd() % 4;
				memset(pic + W * (frame % 25 * 6), 0, W * 6);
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
				if (frame % 50 == 0) for (int i = 0; i < SIZE; i += 97) pic[i] ^= 1;
				break;
		}
		memcpy(shown, pic, SIZE);
		const bool dithers = (phase == 7 && moves);
		if (dithers) for (int i = 0; i < SIZE; ++i) {
			const int v = pic[i] + (int)(rnd() % 3) - 1;
			shown[i] = (v < 0 ? 0 : v > 255 ? 255 : v);
		}

		if (frame == 0 || frame == 130 || frame == 285) {
			keyframe(&packet, shown);
			us_exact264_follow(ex, &packet);
			CHECK(us_exact264_can(ex, &raw));
			us_exact264_take(ex, &raw);
			fwrite(packet.data, 1, packet.used, stream);
			fwrite(shown, 1, SIZE, seen);
			continue;
		}
		const uz budget = (phase % 2 ? 6000 : 60000);
		us_exact264_begin(ex, &dest, budget);
		const int strip = (frame % 3 ? 48 : H); // As the lines arrive, or all at once
		for (int y = 0; y < H; y += strip) us_exact264_add(ex, &raw, y, (y + strip < H ? y + strip : H));
		us_exact264_end(ex, &dest);
		CHECK(dest.used <= dest.allocated);
		fwrite(dest.data, 1, dest.used, stream);
		for (int y = 0; y < H * 3 / 2; ++y) fwrite(ex->ref + (y < H ? y : MBH * 16 + y - H) * MBW * 16, 1, W, seen);

		CHECK(off(ex, shown) <= US_EXACT264_NOISE_MOST); // Never more than noise away
		if (dithers && frame % 50 > 20) noisy = (dest.used > noisy ? dest.used : noisy);
		if (frame % 50 >= 45) {
			if (phase != 1 && phase != 3) CHECK(off(ex, shown) == 0); // Little budget: may take longer
			if (off(ex, shown) == 0) idle = (dest.used > idle ? dest.used : idle);
		}
	}
	CHECK(idle > 0 && idle < 20);				// Nothing moves: nothing to say
	CHECK(noisy > 0 && noisy < 6000 / 4);		// Noise alone: a part of the budget
	raw.width -= 32;
	CHECK(!us_exact264_can(ex, &raw)); // Not of the size of this stream
	raw.width += 32;
	dest.used = 40; // And one that is cut short says nothing it does not have
	us_exact264_follow(ex, &(us_frame_s){.data = packet.data, .used = 9});
	CHECK(!us_exact264_can(ex, &raw));

	fclose(stream); fclose(seen);
	us_exact264_destroy(ex); free(packet.data); free(dest.data);
	printf("400 frames written; a still one takes %zu bytes, a noisy one up to %zu of 6000\n", idle, noisy);
	return 0;
}
