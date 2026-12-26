// Who asks for a keyframe through a memory sink, and when it is made (patches/ustreamer 0012). A reader that missed a
// frame asks until it comes, and not more than twice a second; one that comes costs the others one keyframe.

#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

#include <linux/videodev2.h>

#include "libs/types.h"
#include "libs/frame.h"
#include "libs/memsink.h"
#include "libs/memsinksh.h"

static us_memsink_shared_s mem = {.format = V4L2_PIX_FMT_H264};
static us_memsink_gap_s gap;

static bool read_wanting(u64 id, bool key, bool wanted) { // Whether it asks for a keyframe before it takes this one
	static u64 last = 0;
	mem.id = id;
	mem.key = key;
	const bool asks = us_memsinksh_needs_key(&mem, last, wanted, &gap);
	last = id;
	return asks;
}

static bool read_frame(u64 id, bool key) { return read_wanting(id, key, false); }

static int joins(int viewers) { // Keyframes in 1.3 s, for viewers that come one after the other
	us_memsink_keys_s keys = {.made_ts = 0};
	us_memsink_gap_s gaps[4] = {0};
	us_memsink_shared_s sink = {.format = V4L2_PIX_FMT_H264, .id = 1000};
	bool has[4] = {0}, next = false; // Whether a viewer has got its keyframe, and whether the next frame is one
	int made = 0;
	for (int n = 0; n < 130; ++n) {
		++sink.id;
		sink.key = next;
		made += sink.key;
		const bool wanted = sink.wants.key;
		if (sink.key) sink.wants.key = false; // As us_memsink_server_x_put()
		next = us_memsinksh_makes_key(&keys, sink.key, wanted);
		for (int i = 0; i < viewers; ++i) {
			if (n < 10 + i * 4) continue;
			if (us_memsinksh_needs_key(&sink, sink.id - 1, !has[i], &gaps[i])) sink.wants.key = true;
			has[i] = (has[i] || sink.key);
		}
		usleep(10000);
	}
	for (int i = 0; i < viewers; ++i) if (!has[i]) return -1;
	return made;
}

static bool heard(bool quiet_last) { // A real sink: whether the writer hears one reader when another asks for nothing
	us_memsink_s *const writer = us_memsink_init_opened("writer", "test::gap::h264", true, 0600, true, 10, 1);
	us_memsink_s *const asks = us_memsink_init_opened("asks", "test::gap::h264", false, 0, false, 0, 1);
	us_memsink_s *const quiet = us_memsink_init_opened("quiet", "test::gap::h264", false, 0, false, 0, 1);
	if (writer == NULL || asks == NULL || quiet == NULL) return false;
	us_frame_s *const frame = us_frame_init(), *const got = us_frame_init();
	us_frame_set_data(frame, (const u8*)"frame", 5);
	frame->format = V4L2_PIX_FMT_H264;
	const us_memsink_wants_s wants = {.key = true};
	us_memsink_wants_s seen = {0};
	for (int n = 0; n < 4; ++n) { // The first ones are for the readers to be known
		seen.key = false;
		us_memsink_server_put(writer, frame, &seen);
		if (!quiet_last) us_memsink_client_get(quiet, got, NULL, NULL);
		us_memsink_client_get(asks, got, NULL, &wants);
		if (quiet_last) us_memsink_client_get(quiet, got, NULL, NULL);
	}
	const bool ok = (seen.key && got->used == 5);
	frame->key = true; // They get it, and nobody asks any more
	us_memsink_server_put(writer, frame, &seen);
	us_memsink_client_get(asks, got, NULL, &wants);
	us_memsink_client_get(quiet, got, NULL, NULL);
	us_memsink_server_put(writer, frame, &seen);
	us_frame_destroy(frame);
	us_frame_destroy(got);
	us_memsink_destroy(quiet);
	us_memsink_destroy(asks);
	us_memsink_destroy(writer);
	return (ok && !seen.key);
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

	CHECK(read_wanting(27, false, true));	// It wants one, and asks in every frame until it is there
	CHECK(read_wanting(28, false, true));
	CHECK(!read_wanting(29, true, true));	// This is the one
	CHECK(read_wanting(30, false, true));	// Another one comes
	CHECK(!read_frame(31, true));

	mem.format = V4L2_PIX_FMT_JPEG;	// Each picture is whole
	CHECK(!read_wanting(40, false, true));

	CHECK(joins(1) == 1);	// One that comes: one keyframe
	CHECK(joins(3) == 2);	// Three in 80 ms: one for the first, and one half a second later for the others

	CHECK(heard(false));
	CHECK(heard(true));

	{ // However many ask and however often
		us_memsink_keys_s keys = {0};
		CHECK(!us_memsinksh_makes_key(&keys, false, false));
		CHECK(us_memsinksh_makes_key(&keys, false, true));
		CHECK(us_memsinksh_makes_key(&keys, false, false));	// The encoder did not make it
		CHECK(!us_memsinksh_makes_key(&keys, true, true));	// Who asked has got it
		CHECK(!us_memsinksh_makes_key(&keys, false, true));	// Too soon
		usleep(520000);
		CHECK(us_memsinksh_makes_key(&keys, false, false));	// But not forgotten
		CHECK(!us_memsinksh_makes_key(&keys, true, false));
		usleep(520000);
		CHECK(!us_memsinksh_makes_key(&keys, false, false));	// Nobody asks
	}
	puts("missed frames and keyframes: ok");
	return 0;
}
