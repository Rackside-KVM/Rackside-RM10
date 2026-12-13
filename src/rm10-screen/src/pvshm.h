/* The preview file the streamer writes (docs/dev/front-screen.md, "Live preview"): a 64 byte header and a
 * W x H XRGB8888 frame. This is our own format; the app reads it with these functions. */
#pragma once

#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/stat.h>
#include <sys/types.h>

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
	uint64_t reserved0;
	uint64_t frame_ts;      /* CLOCK_MONOTONIC ms, the streamer's */
	uint8_t reserved[16];
};

_Static_assert(sizeof(struct pvshm_header) == PVSHM_HEADER, "header is 64 bytes");
_Static_assert(offsetof(struct pvshm_header, seq) == 16, "seq at 16");
_Static_assert(offsetof(struct pvshm_header, frame_ts) == 40, "frame_ts at 40");

/* A mapped file of size bytes holds a frame of w x h: magic, version and sizes right. */
bool pvshm_valid(const void *map, size_t size, uint32_t w, uint32_t h);

/* The file is one the streamer made: a regular file with one link, of the user the streamer runs as, with at
 * least need bytes. (The screen does not trust what it finds in a folder, even its own.) */
bool pvshm_file_ok(const struct stat *st, uid_t owner, size_t need);

/* The path still leads to the file that was mapped (st_dev and st_ino of both): a run of the streamer makes
 * a new file, and a frame will never come in the old one. */
bool pvshm_same_file(const struct stat *mapped, const struct stat *now);

/* The two ends of the seqlock read. begin: the seq to read the frame at, 0 when there is no whole frame now
 * (none yet, or the streamer is writing). same: the seq is still that one after the copy. */
uint32_t pvshm_seq_begin(const void *map);
bool pvshm_seq_same(const void *map, uint32_t seq);

/* What the preview thread does in one step (every 66 ms). now, last_new (when a new frame came, or the
 * session began) and opened (when the file was last mapped, 0 for never) are in ms of one clock; have_map: the
 * file is mapped; got_new: a frame with a new seq was read. The answer is the or of:
 * PV_PUBLISH: show the frame; PV_REOPEN: no new frame for a while, map the file again (it may be another
 * inode); PV_FALLBACK: no frame at all for longer, the streamer has no preview file, use /snapshot. */
#define PV_PUBLISH 1u
#define PV_REOPEN 2u
#define PV_FALLBACK 4u
#define PV_STALE_MS 2000
#define PV_FALLBACK_MS 5000
unsigned pv_step(uint64_t now, bool have_map, bool got_new, uint64_t last_new, uint64_t opened);

/* For tests only: called after the copy and before the second read of seq. */
extern void (*pvshm_between_hook)(void *map);

/* Copies the w x h frame when it is whole (the seqlock) and made at or after min_ts; *seq is the frame's.
 * false: no frame yet, one being written (after a few tries), or an old one. */
bool pvshm_read(const void *map, uint32_t w, uint32_t h, uint32_t *dst, uint64_t min_ts, uint32_t *seq, bool *online);
