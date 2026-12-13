#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "preview_scale.h"

static int failures;
static us_preview_tabs_s tabs;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "%d: %s\n", __LINE__, #c); failures++; } } while (0)

static void mk_nv12(uint8_t *buf, unsigned w, unsigned h, uint8_t y, uint8_t cb, uint8_t cr) {
	memset(buf, y, (size_t)w * h);
	for (size_t i = 0; i < (size_t)w * h / 2; i += 2) { buf[(size_t)w * h + i] = cb; buf[(size_t)w * h + i + 1] = cr; }
}

static unsigned ch(uint32_t px, int shift) { return (px >> shift) & 255; }

// Reference: the method with plain byte reads, written out again
static uint32_t ref_px(const us_preview_src_s *s, unsigned fw, unsigned fh, unsigned x, unsigned y) {
	unsigned x0 = (unsigned)((uint64_t)x * s->width / fw), x1 = (unsigned)((uint64_t)(x + 1) * s->width / fw);
	unsigned y0 = (unsigned)((uint64_t)y * s->height / fh), y1 = (unsigned)((uint64_t)(y + 1) * s->height / fh);
	unsigned bw = x1 > x0 ? x1 - x0 : 1, bh = y1 > y0 ? y1 - y0 : 1;
	unsigned ys = 0;
	for (unsigned j = 0; j < 4; j++) for (unsigned i = 0; i < 4; i++) {
		unsigned sx = x0 + (2 * i + 1) * bw / 8, sy = y0 + (2 * j + 1) * bh / 8;
		if (sx >= s->width) sx = s->width - 1;
		if (sy >= s->height) sy = s->height - 1;
		ys += s->data[(size_t)sy * s->stride + sx];
	}
	// Only the grey is compared: Cb = Cr = 128 in these frames
	return ((ys + 8) >> 4);
}

int main(void) {
	static uint32_t dst[320 * 180];
	unsigned x, y, w, h;

	us_preview_fit(3840, 2160, 320, 180, &x, &y, &w, &h);
	CHECK(x == 0 && y == 0 && w == 320 && h == 180);
	us_preview_fit(1920, 1200, 320, 180, &x, &y, &w, &h);   // 16:10: bars at the sides
	CHECK(w == 288 && h == 180 && x == 16 && y == 0);
	us_preview_fit(1024, 1280, 320, 180, &x, &y, &w, &h);   // 4:5: narrow
	CHECK(h == 180 && w == 144 && x == 88);
	// The real layout of the device's 4K capture, and others, in a buffer of exactly the size of the frame (the
	// sanitizers see a read past it, of the odd sizes too): every row of the picture is written, from the first
	// to the last, the picture grows from top to bottom as the source's rows do, and it is the average of an
	// independent reading of the source.
	{
		static uint32_t big[1024 * 1024];
		unsigned sizes[][5] = {
			{3840, 2160, 3840, 320, 180}, {3840, 2160, 4096, 320, 180}, {1920, 1080, 1920, 320, 180},
			{2560, 1440, 2560, 320, 180}, {1280, 720, 1280, 320, 180}, {1920, 1200, 1920, 320, 180},
			{640, 480, 640, 320, 180}, {5120, 2880, 5120, 320, 180},
			// Odd sizes: the HDMI source may be anything
			{640, 481, 640, 320, 180}, {640, 601, 640, 320, 180}, {32, 5, 32, 1024, 1024},
			{1366, 767, 1366, 1024, 1024}, {33, 4, 33, 320, 180}, {33, 5, 33, 320, 180}, {3, 3, 3, 320, 180},
			{2, 2, 2, 320, 180}, {1367, 769, 1368, 320, 180},
		};
		for (unsigned k = 0; k < sizeof(sizes) / sizeof(sizes[0]); k++) {
			unsigned W = sizes[k][0], H = sizes[k][1], S = sizes[k][2], DW = sizes[k][3], DH = sizes[k][4];
			unsigned fx, fy, fw, fh;
			us_preview_src_s s = {US_PREVIEW_SRC_NV12, NULL, W, H, S};
			uint8_t *f = malloc(us_preview_src_size(&s));
			s.data = f;
			us_preview_fit(W, H, DW, DH, &fx, &fy, &fw, &fh);
			memset(f + (size_t)S * H, 128, us_preview_src_size(&s) - (size_t)S * H);
			srand(7);
			for (unsigned r = 0; r < H; r++) for (unsigned c = 0; c < S; c++) f[(size_t)r * S + c] = (uint8_t)((r * 200 / H) + (rand() % 40));
			memset(big, 0, sizeof(big));
			CHECK(us_preview_scale(&s, big, DW, DH, &tabs));
			int unwritten = 0, backwards = 0;
			for (unsigned y = 0; y < fh; y++) for (unsigned x = 0; x < fw; x++) {
				uint32_t px = big[(fy + y) * DW + fx + x];
				if ((px >> 24) != 0xFF) unwritten++;
				if (W >= 4 * fw && y >= 10 && x == fw / 2 && ch(px, 8) + 20 < ch(big[(fy + y - 10) * DW + fx + x], 8)) backwards++;
				if (ch(px, 8) != ref_px(&s, fw, fh, x, y)) { unwritten += 1000; }
			}
			if (unwritten || backwards) fprintf(stderr, "size %ux%u stride %u: unwritten/different %d, backwards %d\n", W, H, S, unwritten, backwards);
			CHECK(unwritten == 0);
			CHECK(backwards == 0);
			if (H > 100) CHECK(ch(big[(fy + fh - 1) * DW + fx + fw / 2], 8) > 150);   // the bottom is the bright end
			free(f);
		}
	}
	// Colour at the odd edge: the last CbCr pair is read, not the byte past the row
	{
		static uint32_t d[320 * 180];
		unsigned W = 33, H = 5, S = 33;
		us_preview_src_s s = {US_PREVIEW_SRC_NV12, NULL, W, H, S};
		uint8_t *f = malloc(us_preview_src_size(&s));
		s.data = f;
		memset(f, 128, (size_t)S * H);
		for (unsigned r = 0; r < 3; r++) for (unsigned c = 0; c + 1 < S; c += 2) { f[(size_t)S * H + (size_t)r * S + c] = 128; f[(size_t)S * H + (size_t)r * S + c + 1] = 255; } // Cr = 255 everywhere (a last pair stops at 31)
		CHECK(us_preview_scale(&s, d, 320, 180, &tabs));
		uint32_t px = d[90 * 320 + 160];
		CHECK(ch(px, 16) > 200 && ch(px, 8) < 100);   // red
		free(f);
	}
	// Whether a client counts: now, 2 s ago, a time to come, another unit
	CHECK(!us_preview_client_active(0, 5000, 2000));
	CHECK(us_preview_client_active(5000, 5000, 2000));
	CHECK(us_preview_client_active(4000, 5000, 2000));
	CHECK(!us_preview_client_active(3000, 5000, 2000));
	CHECK(us_preview_client_active(5050, 5000, 2000));          // a little ahead of us: still a client
	CHECK(!us_preview_client_active(5101, 5000, 2000));
	CHECK(!us_preview_client_active(5000ull * 1000, 5000, 2000)); // microseconds for milliseconds
	CHECK(us_preview_client_active(1, 1, 2000));

	// Flat 4K NV12: known JFIF colours
	{
		unsigned W = 3840, H = 2160;
		uint8_t *f = malloc((size_t)W * H * 3 / 2);
		us_preview_src_s s = {US_PREVIEW_SRC_NV12, f, W, H, W};
		mk_nv12(f, W, H, 255, 128, 128);
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(dst[0] == 0xFFFFFFFFu && dst[320 * 180 - 1] == 0xFFFFFFFFu);
		mk_nv12(f, W, H, 0, 128, 128);
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(dst[90 * 320 + 160] == 0xFF000000u);
		mk_nv12(f, W, H, 128, 128, 128);
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(dst[5] == 0xFF808080u);
		// Cr at max, Y 76, Cb 85: libjpeg's own red, R=254.05 (76 + 1.402*127), G=0.1 (->0), B ~0 (76 - 1.772*43 = -0.2)
		mk_nv12(f, W, H, 76, 85, 255);
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(ch(dst[100], 16) >= 253 && ch(dst[100], 8) <= 2 && ch(dst[100], 0) <= 2);
		free(f);
	}
	// One pixel checker: nearest would show 0 or 255, the grid averages to the middle
	{
		unsigned W = 3840, H = 2160;
		uint8_t *f = malloc((size_t)W * H * 3 / 2);
		us_preview_src_s s = {US_PREVIEW_SRC_NV12, f, W, H, W};
		mk_nv12(f, W, H, 0, 128, 128);
		for (unsigned r = 0; r < H; ++r) for (unsigned c = 0; c < W; ++c) f[(size_t)r * W + c] = ((r + c) & 1) ? 255 : 0;
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		for (unsigned i = 0; i < 320 * 180; i += 977) { unsigned g = ch(dst[i], 8); CHECK(g >= 120 && g <= 136); }
		free(f);
	}
	// Left half white, right half black: the edge is at column 160
	{
		unsigned W = 1920, H = 1080;
		uint8_t *f = malloc((size_t)W * H * 3 / 2);
		us_preview_src_s s = {US_PREVIEW_SRC_NV12, f, W, H, W};
		mk_nv12(f, W, H, 0, 128, 128);
		for (unsigned r = 0; r < H; ++r) memset(f + (size_t)r * W, 255, W / 2);
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(ch(dst[50 * 320 + 100], 8) == 255 && ch(dst[50 * 320 + 200], 8) == 0);
		free(f);
	}
	// Letterbox and a stride wider than the width; the bars are black
	{
		unsigned W = 1920, H = 1200, S = 1984;
		uint8_t *f = malloc((size_t)S * H * 3 / 2);
		us_preview_src_s s = {US_PREVIEW_SRC_NV12, f, W, H, S};
		mk_nv12(f, S, H, 255, 128, 128);
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(dst[50 * 320 + 5] == 0xFF000000u || dst[50 * 320 + 5] == 0);
		CHECK(dst[50 * 320 + 16] == 0xFFFFFFFFu && dst[50 * 320 + 303] == 0xFFFFFFFFu && dst[50 * 320 + 304] == 0);
		free(f);
	}
	// RGB24 (the no-signal frame) and BGR24; unsupported format
	{
		unsigned W = 640, H = 480;
		uint8_t *f = malloc((size_t)W * H * 3);
		for (size_t i = 0; i < (size_t)W * H; ++i) { f[i * 3] = 10; f[i * 3 + 1] = 20; f[i * 3 + 2] = 30; }
		us_preview_src_s s = {US_PREVIEW_SRC_RGB24, f, W, H, W * 3};
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(dst[90 * 320 + 160] == 0xFF0A141Eu);
		s.fmt = US_PREVIEW_SRC_BGR24;
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(dst[90 * 320 + 160] == 0xFF1E140Au);
		s.fmt = (us_preview_src_fmt_e)99;
		CHECK(!us_preview_scale(&s, dst, 320, 180, &tabs));
		s.fmt = US_PREVIEW_SRC_RGB24; s.stride = 10;
		CHECK(!us_preview_scale(&s, dst, 320, 180, &tabs));
		free(f);
	}
	// A small source (smaller than the preview) still works
	{
		uint8_t f[8 * 8 * 3 / 2];
		us_preview_src_s s = {US_PREVIEW_SRC_NV12, f, 8, 8, 8};
		mk_nv12(f, 8, 8, 128, 128, 128);
		CHECK(us_preview_scale(&s, dst, 320, 180, &tabs));
		CHECK(dst[90 * 320 + 160] == 0xFF808080u);
	}
	if (failures) { fprintf(stderr, "%d failed\n", failures); return 1; }
	puts("ok");
	return 0;
}
