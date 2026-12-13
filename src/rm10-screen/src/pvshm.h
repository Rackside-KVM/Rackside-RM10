/* The preview file the streamer writes (docs/dev/front-screen.md, "Live preview"): a 64 byte header and a
 * W x H XRGB8888 frame. This is our own format; the app reads it with these functions. */
#pragma once

#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>

#define PVSHM_MAGIC "RM10PRV1"
#define PVSHM_VERSION 1u
#define PVSHM_HEADER 64u

struct pvshm_header {
	char magic[8];
	uint32_t version;
	uint32_t header_size;
	uint32_t seq;           /* odd while the streamer writes; 0 before its first frame */
	uint32_t width;
	uint32_t height;
	uint32_t online;        /* 0: the "no live video" frame */
	uint64_t client_ts;     /* CLOCK_MONOTONIC ms, ours */
	uint64_t frame_ts;      /* CLOCK_MONOTONIC ms, the streamer's */
	uint8_t reserved[16];
};

_Static_assert(sizeof(struct pvshm_header) == PVSHM_HEADER, "header is 64 bytes");
_Static_assert(offsetof(struct pvshm_header, seq) == 16, "seq at 16");
_Static_assert(offsetof(struct pvshm_header, client_ts) == 32, "client_ts at 32");
_Static_assert(offsetof(struct pvshm_header, frame_ts) == 40, "frame_ts at 40");

/* A mapped file of size bytes holds a frame of w x h: magic, version and sizes right. */
bool pvshm_valid(const void *map, size_t size, uint32_t w, uint32_t h);

/* Tells the streamer someone watches (it makes frames for 2 s after this). */
void pvshm_touch(void *map, uint64_t now_ms);

/* Copies the w x h frame when it is whole (the seqlock) and made at or after min_ts; *seq is the frame's.
 * false: no frame yet, one being written (after a few tries), or an old one. */
bool pvshm_read(const void *map, uint32_t w, uint32_t h, uint32_t *dst, uint64_t min_ts, uint32_t *seq, bool *online);
