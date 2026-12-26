// A reader of a memory sink that missed a frame asks for a keyframe (patches/ustreamer 0012): until it comes, and not
// more than twice a second.

#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

#include <linux/videodev2.h>

#include "libs/types.h"
#include "libs/memsinksh.h"

static us_memsink_shared_s mem = {.format = V4L2_PIX_FMT_H264};
static us_memsink_gap_s gap;

static bool read_frame(u64 id, bool key) { // Whether the reader asks for a keyframe before it takes this one
	static u64 last = 0;
	mem.id = id;
	mem.key = key;
	const bool asks = us_memsinksh_needs_key(&mem, last, &gap);
	last = id;
	return asks;
}

#define CHECK(x) { if (!(x)) { fprintf(stderr, "line %d: %s\n", __LINE__, #x); return 1; } }

int main(void) {
	CHECK(!read_frame(10, false));	// The first one: nothing was missed
	CHECK(!read_frame(11, false));
	CHECK(read_frame(13, false));	// 12 was
	CHECK(!read_frame(14, false));	// Asked for already
	CHECK(!read_frame(15, true));
	CHECK(!read_frame(17, false));	// Another one, too soon after the last time
	usleep(520000);
	CHECK(read_frame(18, false));	// It was not forgotten
	CHECK(!read_frame(19, false));
	usleep(520000);
	CHECK(read_frame(20, false));	// Nobody made it
	CHECK(!read_frame(25, true));	// Missed some, but this one does not need them
	usleep(520000);
	CHECK(!read_frame(26, false));
	mem.format = V4L2_PIX_FMT_JPEG;	// Each picture is whole
	CHECK(!read_frame(40, false));
	puts("missed frames: ok");
	return 0;
}
