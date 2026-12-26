// An encoder for the tests of exact264: H.264 whose macroblocks all carry their pixels (I_PCM), so that what a viewer
// sees of it is known without a decoder.

#pragma once

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <linux/videodev2.h>

#include "libs/types.h"
#include "libs/frame.h"

typedef struct {
	int width, height, mbw, mbh;
	int num_bits, poc_bits;	// Of frame_num and pic_order_cnt_lsb
	uint num, poc, idr;		// Of the last frame
	bool cabac, more_order, groups, two_refs, two_refs_b, weights, no_filter_control, constrained, redundant, unreferenced;
	u8 *out;
	uz used;
	uint acc, bits;
} fake_s;

static u32 rnd_state = 2463534242u;
static u32 rnd(void) {
	u32 s = rnd_state;
	s ^= s << 13; s ^= s >> 17; s ^= s << 5;
	return rnd_state = s;
}

static fake_s fake_init(int width, int height, int num_bits, int poc_bits) {
	const int mbw = (width + 15) / 16, mbh = (height + 15) / 16;
	return (fake_s){
		.width = width, .height = height, .mbw = mbw, .mbh = mbh, .num_bits = num_bits, .poc_bits = poc_bits,
		.out = malloc((uz)mbw * mbh * 400 + 1024)};
}

static void bit(fake_s *e, uint value) {
	e->acc = (e->acc << 1) | (value & 1);
	if (++e->bits == 8) { e->out[e->used++] = e->acc; e->acc = e->bits = 0; }
}

static void put(fake_s *e, u32 value, int count) { while (count-- > 0) bit(e, value >> count); }

static void ue(fake_s *e, u32 value) {
	int n = 0;
	while ((value + 1) >> (n + 1)) ++n;
	put(e, 0, n); put(e, value + 1, n + 1);
}

static void align(fake_s *e) { while (e->bits) bit(e, 0); }

static void nal(fake_s *e, us_frame_s *packet) { // With the bytes that keep start codes away
	int zeros = 0;
	bit(e, 1); align(e);
	us_frame_realloc_data(packet, packet->used + e->used * 3 / 2 + 8);
	memcpy(packet->data + packet->used, "\0\0\0\1", 4); packet->used += 4;
	for (uz i = 0; i < e->used; ++i) {
		if (zeros >= 2 && e->out[i] <= 3) { packet->data[packet->used++] = 3; zeros = 0; }
		packet->data[packet->used++] = e->out[i];
		zeros = (e->out[i] ? 0 : zeros + 1);
	}
	e->used = 0;
}

// The next frame, of @pic (NV12, no gaps between the lines). NULL: only what is before the macroblocks
static void fake_encode(fake_s *e, us_frame_s *packet, const u8 *pic, bool key) {
	const int w = e->width, h = e->height;
	packet->used = 0;
	packet->key = key;
	if (key) {
		put(e, 0x67, 8); put(e, 66, 8); put(e, 0xC0, 8); put(e, 51, 8);
		ue(e, 0); ue(e, e->num_bits - 4); ue(e, 0); ue(e, e->poc_bits - 4); ue(e, 1); bit(e, 0);
		ue(e, e->mbw - 1); ue(e, e->mbh - 1); bit(e, 1); bit(e, 1);
		const int across = (e->mbw * 16 - w) / 2, down = (e->mbh * 16 - h) / 2;
		bit(e, across || down);
		if (across || down) { ue(e, 0); ue(e, across); ue(e, 0); ue(e, down); }
		bit(e, 0);
		nal(e, packet);
		put(e, 0x68, 8); ue(e, 0); ue(e, 0); bit(e, e->cabac); bit(e, e->more_order); ue(e, e->groups);
		ue(e, e->two_refs); ue(e, e->two_refs_b); bit(e, e->weights); put(e, 0, 2); ue(e, 0); ue(e, 0); ue(e, 0);
		bit(e, !e->no_filter_control); bit(e, e->constrained); bit(e, e->redundant);
		nal(e, packet);
		e->num = e->poc = 0;
		put(e, (e->unreferenced ? 0x05 : 0x65), 8);
		ue(e, 0); ue(e, 7); ue(e, 0); put(e, 0, e->num_bits); ue(e, e->idr++ & 1); put(e, 0, e->poc_bits);
		put(e, 0, 2); ue(e, 0);
	} else {
		e->num = (e->num + 1) & ((1u << e->num_bits) - 1);
		e->poc = (e->poc + 2) & ((1u << e->poc_bits) - 1);
		put(e, (e->unreferenced ? 0x01 : 0x61), 8);
		ue(e, 0); ue(e, 5); ue(e, 0); put(e, e->num, e->num_bits); put(e, e->poc, e->poc_bits);
		put(e, 0, 3); ue(e, 0);
	}
	ue(e, 1);
#	define EDGE(at, size) ((at) >= (size) ? (size) - 1 : (at))
	for (int my = 0; pic != NULL && my < e->mbh; ++my) for (int mx = 0; mx < e->mbw; ++mx) {
		if (!key) ue(e, 0);
		ue(e, (key ? 25 : 30)); align(e);
		for (int y = 0; y < 16; ++y) for (int x = 0; x < 16; ++x)
			e->out[e->used++] = pic[EDGE(my * 16 + y, h) * w + EDGE(mx * 16 + x, w)];
		for (int c = 0; c < 2; ++c) for (int y = 0; y < 8; ++y) for (int x = 0; x < 8; ++x)
			e->out[e->used++] = pic[(h + EDGE(my * 8 + y, h / 2)) * w + EDGE(mx * 8 + x, w / 2) * 2 + c];
	}
	nal(e, packet);
}

// A frame that ustreamer wrote has to go on from the last one: a decoder may refuse a gap in the numbers, and FFmpeg
// says nothing. True if it does, and then the encoder's numbers go on from it.
static bool fake_goes_on(fake_s *e, const us_frame_s *packet) {
	const u8 *const d = packet->data;
	const uint num = (e->num + 1) & ((1u << e->num_bits) - 1);
	const uint poc = (e->poc + 2) & ((1u << e->poc_bits) - 1);
	fake_s want = {.out = (u8[16]){0}};
	put(&want, 0x41, 8); ue(&want, 0); ue(&want, 0); ue(&want, 0); put(&want, num, e->num_bits); put(&want, poc, e->poc_bits);
	const uint count = want.used * 8 + want.bits;
	align(&want);
	u8 head[16] = {0}; // Without the bytes that keep start codes away
	uint at = 0, zeros = 0;
	for (uz i = 4; i < packet->used && at < sizeof(head); ++i) {
		if (zeros >= 2 && d[i] == 3) { zeros = 0; continue; }
		zeros = (d[i] ? 0 : zeros + 1);
		head[at++] = d[i];
	}
	bool ok = (packet->used > 5 && memcmp(d, "\0\0\0\1", 4) == 0 && d[packet->used - 1] != 0);
	for (uint i = 0; i < count; ++i) ok = (ok && !(((head[i / 8] ^ want.out[i / 8]) >> (7 - i % 8)) & 1));
	for (uz i = 6; i < packet->used; ++i) ok = (ok && !(i - 2 >= 4 && d[i - 2] == 0 && d[i - 1] == 0 && d[i] < 3));
	e->num = num;
	e->poc = poc;
	return ok;
}
