// The 4K60 signal as the bridge gives it (its RGB to YCbCr of a 4:2:0 picture, in NV16), unpacked and compared
// with the mean of the picture it was made from
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "packed420.h"

#ifdef WITH_SCALAR
// The same file built without NEON (-U__ARM_NEON -Dus_packed420_to_nv12=scalar_to_nv12)
void scalar_to_nv12(const u8 *src, uint src_stride, u8 *dest, uint dest_stride, uint from, uint lines);
#endif

#define W US_PACKED420_WIDTH
#define SH US_PACKED420_SRC_HEIGHT
#define DH US_PACKED420_HEIGHT

static int failures;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "%d: %s\n", __LINE__, #c); failures++; } } while (0)

static double pic_y(uint x, uint y) { return 16 + 219 * (0.5 + 0.5 * sin(x * 0.004 + y * 0.003)); } // x: 0 to 3839
static double pic_c(uint x, uint y, int cr) { return 128 + 100 * sin(x * 0.005 + (cr ? -1 : 1) * y * 0.004 + cr); }
static u8 clamp(double v) { return (v < 0 ? 0 : (v > 255 ? 255 : (u8)lrint(v))); }

// One line of the capture: G even brightness, R odd brightness, B the colour of the line; then RGB to BT.709 limited
static void bridge(uint line, u8 *y, u8 *uv) {
	double u[2] = {0}, v[2] = {0};
	for (uint x = 0; x < W; ++x) {
		const double g = pic_y(x * 2, line), r = pic_y(x * 2 + 1, line), b = pic_c(x * 2, line & ~1u, line & 1);
		const double l = 0.2126 * r + 0.7152 * g + 0.0722 * b;
		y[x] = clamp(16 + l * 219 / 255);
		u[x & 1] = 128 + (b - l) / 1.8556 * 224 / 255;
		v[x & 1] = 128 + (r - l) / 1.5748 * 224 / 255;
		if (x & 1) {
			uv[x - 1] = clamp((u[0] + u[1]) / 2);
			uv[x] = clamp((v[0] + v[1]) / 2);
		}
	}
}

int main(void) {
	const uint src_stride = W + 64, dest_stride = W + 32;
	const uz src_size = (uz)src_stride * SH * 2, dest_size = (uz)dest_stride * DH * 3 / 2;
	// Exactly their size: the sanitizers see a read or a write past them
	u8 *src = calloc(1, src_size), *dest = malloc(dest_size), *again = malloc(dest_size);
	CHECK(src != NULL && dest != NULL && again != NULL);
	for (uint line = 0; line < SH; ++line) {
		bridge(line, src + (uz)src_stride * line, src + (uz)src_stride * (SH + line));
	}
	memset(dest, 0xA5, dest_size);
	memset(again, 0xA5, dest_size);
	us_packed420_to_nv12(src, src_stride, dest, dest_stride, 0, SH);

	double worst_y = 0, worst_c = 0;
	for (uint y = 0; y < DH; ++y) {
		for (uint x = 0; x < W; ++x) {
			const double want = (pic_y(x * 2, y * 2) + pic_y(x * 2 + 1, y * 2)
				+ pic_y(x * 2, y * 2 + 1) + pic_y(x * 2 + 1, y * 2 + 1)) / 4;
			worst_y = fmax(worst_y, fabs(dest[(uz)dest_stride * y + x] - want));
		}
	}
	for (uint y = 0; y < DH / 2; ++y) {
		for (uint x = 0; x < W; ++x) {
			const uint px = x / 2 * 4, py = y * 4; // The four samples of 4:2:0 that make this one
			const double want = (pic_c(px, py, x & 1) + pic_c(px + 2, py, x & 1)
				+ pic_c(px, py + 2, x & 1) + pic_c(px + 2, py + 2, x & 1)) / 4;
			worst_c = fmax(worst_c, fabs(dest[(uz)dest_stride * (DH + y) + x] - want));
		}
	}
	printf("worst error: brightness %.1f, colour %.1f of 255\n", worst_y, worst_c);
	CHECK(worst_y <= 3);
	CHECK(worst_c <= 4);

	// The padding of each line is not written, and strips give what the whole gives
	for (uint y = 0; y < DH * 3 / 2; ++y) {
		CHECK(dest[(uz)dest_stride * y + W] == 0xA5 && dest[(uz)dest_stride * (y + 1) - 1] == 0xA5);
	}
	for (uint line = 0; line < SH; line += 120) {
		us_packed420_to_nv12(src, src_stride, again, dest_stride, line, 120);
	}
	CHECK(!memcmp(dest, again, dest_size));

#	ifdef WITH_SCALAR
	// The vector instructions give what the plain arithmetic gives, also for values no picture has
	scalar_to_nv12(src, src_stride, again, dest_stride, 0, SH);
	CHECK(!memcmp(dest, again, dest_size));
	u8 *const noise = malloc(src_size);
	CHECK(noise != NULL);
	uint32_t seed = 1;
	for (uz i = 0; i < src_size; ++i) {
		seed = seed * 1664525 + 1013904223;
		const u8 value = seed >> 24;
		noise[i] = (i / src_stride % 16 < 8 ? value : (value & 1 ? 255 : 0)); // The ends of the range too
	}
	us_packed420_to_nv12(noise, src_stride, dest, dest_stride, 0, SH);
	scalar_to_nv12(noise, src_stride, again, dest_stride, 0, SH);
	CHECK(!memcmp(dest, again, dest_size));
	free(noise);
	printf("compared with the plain arithmetic\n");
#	endif

	// Black, white and values no picture has: the ends of the range hold
	memset(src, 16, (uz)src_stride * SH);
	memset(src + (uz)src_stride * SH, 128, (uz)src_stride * SH);
	us_packed420_to_nv12(src, src_stride, dest, dest_stride, 0, 4);
	CHECK(dest[0] <= 1);
	memset(src, 255, src_size);
	us_packed420_to_nv12(src, src_stride, dest, dest_stride, 0, 4);
	CHECK(dest[0] == 255);
	memset(src, 0, src_size);
	us_packed420_to_nv12(src, src_stride, dest, dest_stride, 0, 4);
	CHECK(dest[0] == 0 && dest[(uz)dest_stride * DH] == 0);

	free(src);
	free(dest);
	free(again);
	printf("%s\n", failures ? "FAIL" : "PASS");
	return failures != 0;
}
