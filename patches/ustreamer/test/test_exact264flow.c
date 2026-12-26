// Who writes each frame, the encoder or ustreamer (patches/ustreamer 0013): a screen, an encoder made up, and what
// has to come of them. The streams themselves are for test_exact264.c.

#include "libs/exact264flow.h"
#include "fake264.h"

#define W 1280
#define H 720
#define MBS (W / 16 * H / 16)
#define SIZE (W * H * 3 / 2)

#define CHECK(x) { if (!(x)) { fprintf(stderr, "line %d, frame %d: %s\n", __LINE__, s->frame, #x); _Exit(1); } }

typedef struct {
	us_exact264_flow_s *flow;
	fake_s e;
	us_frame_s raw, dest;
	ldf budget;
	float fps;
	int frame;
	int late, gone;			// How many of the next ones have lines that come late, or never
	int keys, ours;			// Frames
	uz bytes, most;			// Of ours
	uz wasted;				// Of one that was given up
	bool deaf;				// The encoder makes no keyframe when it is told to
	bool wants;				// A viewer
} screen_s;

static screen_s *start(uint kbps, float fps) {
	screen_s *s = calloc(1, sizeof(*s));
	s->flow = us_exact264_flow_init();
	s->e = fake_init(W, H, 16, 16);
	s->raw = (us_frame_s){.width = W, .height = H, .stride = W, .format = V4L2_PIX_FMT_NV12, .used = SIZE, .data = malloc(SIZE)};
	for (uz i = 0; i < SIZE; ++i) s->raw.data[i] = 20 + rnd() % 200;
	s->fps = fps;
	s->budget = (ldf)kbps * 1000 / 8 / fps;
	return s;
}

static void stop(screen_s *s) {
	us_exact264_flow_destroy(s->flow); free(s->e.out); free(s->raw.data); free(s->dest.data); free(s);
}

static bool step(screen_s *s) { // A frame. True if ustreamer wrote it
	us_exact264_flow_s *const flow = s->flow;
	++s->frame;
	if (!s->wants && us_exact264_flow_begin(flow, &s->dest, &s->raw, s->budget)) {
		const uint strip = (flow->whole ? H : 96);
		bool ok = true;
		for (uint y = 0; ok && y < H; y += strip) {
			if (y > 0 && y + strip >= H && s->late + s->gone > 0) {
				us_exact264_flow_give_up(flow, (s->late > 0));
				--*(s->late > 0 ? &s->late : &s->gone);
				ok = false;
			} else {
				ok = us_exact264_flow_add(flow, &s->raw, y, US_MIN(y + strip, (uint)H));
			}
		}
		if (ok) {
			us_exact264_flow_end(flow, &s->dest);
			CHECK(fake_goes_on(&s->e, &s->dest));
			CHECK(us_exact264_flow_needs_key(flow));
			CHECK(s->dest.used <= US_EXACT264_FLOW_MOST);
			++s->ours;
			s->bytes += s->dest.used;
			s->most = US_MAX(s->most, s->dest.used);
			return true;
		}
		s->wasted = US_MAX(s->wasted, flow->ex->wr.used);
		CHECK(!us_exact264_flow_begin(flow, &s->dest, &s->raw, s->budget)); // Not before the encoder's
	}
	const bool key = (s->wants || (us_exact264_flow_needs_key(flow) && !s->deaf) || s->frame == 1);
	s->wants = false;
	s->keys += key;
	fake_encode(&s->e, &s->dest, NULL, key);
	us_exact264_flow_encoded(flow, &s->dest, &s->raw, s->budget, s->fps);
	return false;
}

static int until(screen_s *s, bool ours, int most) { // How many frames until one is written here, or is not
	for (int n = 1; n <= most; ++n) if (step(s) == ours) return n;
	return -1;
}

static void fill(screen_s *s, int blocks) { // So many blocks of something else
	for (int n = 0; n < blocks; ++n) {
		const int mx = rnd() % (W / 16), my = rnd() % (H / 16);
		for (int y = 0; y < 16; ++y) for (int x = 0; x < 16; ++x) s->raw.data[(my * 16 + y) * W + mx * 16 + x] = rnd();
	}
}

static bool exact(const screen_s *s) { return memcmp(s->flow->ex->ref, s->raw.data, SIZE) == 0; }

int main(void) {
	{ // Nothing moves: 0.3 s of the encoder, then all of the picture within the bit rate, and then nothing more to say
		screen_s *s = start(20000, 60);
		CHECK(until(s, true, 60) == 20); // The first one has none before it to be compared with
		CHECK(s->keys == 1);
		while (s->flow->ex->held < MBS) CHECK(step(s) && s->dest.used <= s->budget * 1.1);
		CHECK(exact(s) && s->frame < 60 * 2);
		for (int n = 0; n < 600; ++n) CHECK(step(s) && s->dest.used < 20);
		CHECK(s->keys == 1);

		// A viewer that comes: one keyframe, and the exact pixels again soon, because they had been there for long
		s->wants = true;
		CHECK(!step(s) && s->keys == 2);
		CHECK(until(s, true, 60) == 18 && s->keys == 2);

		// Some that come one after the other do not make the others wait longer each time
		for (int n = 0; n < 5; ++n) {
			CHECK(step(s) && step(s));
			s->wants = true;
			CHECK(!step(s) && until(s, true, 60) == 18);
		}
		s->keys -= 5;

		// Another picture altogether: the encoder's, a keyframe, and not much written for nothing
		for (uz i = 0; i < SIZE; ++i) s->raw.data[i] = rnd();
		CHECK(!step(s) && s->keys == 3);
		CHECK(s->wasted > s->budget && s->wasted < s->budget * 3 + W / 16 * 2 * 400);
		stop(s);
	}
	{ // Typing, a pointer: a bit of change in each frame is not a reason to stop, and it is there at once
		screen_s *s = start(20000, 60);
		CHECK(until(s, true, 60) == 20);
		for (int n = 0; n < 1200; ++n) { fill(s, (n % 6 == 0 ? 6 : 2)); CHECK(step(s)); }
		CHECK(exact(s) && s->keys == 1);
		stop(s);
	}
	{ // Bursts: a frame may have more than its share, but they are not paid for with more than the bit rate
		screen_s *s = start(20000, 60);
		until(s, true, 60);
		while (s->flow->ex->held < MBS) step(s);
		const int from = s->ours; s->bytes = 0;
		for (int n = 0; n < 1200; ++n) { fill(s, (n % 4 == 0 ? 230 : 0)); step(s); }
		CHECK(s->ours - from > 1150);
		CHECK(s->bytes / (s->ours - from) < s->budget * 1.15);
		CHECK(s->most > s->budget * 2 && s->most < s->budget * 3 + 1);

		// Too many of them: it stops before 15 frames' share is owed
		int n = 0;
		do fill(s, 280); while (++n < 100 && step(s));
		CHECK(n > 5 && n < 12);
		stop(s);
	}
	{ // Something that moves by fits and starts: longer waits, up to 3 s, instead of a keyframe each time
		screen_s *s = start(20000, 60);
		int waits[6];
		for (int k = 0; k < 6; ++k) {
			waits[k] = until(s, true, 400);
			for (uz i = 0; i < SIZE; ++i) s->raw.data[i] = rnd();
			CHECK(!step(s));
		}
		CHECK(waits[1] >= 36 && waits[1] <= 38 && waits[2] >= 72 && waits[2] <= 74 && waits[5] >= 180 && waits[5] <= 182);
		until(s, true, 400);
		for (int n = 0; n < 150; ++n) CHECK(step(s)); // Calm for long: from the beginning
		s->wants = true;
		CHECK(!step(s) && until(s, true, 60) == 18);
		stop(s);
	}
	{ // The encoder does not make the keyframe: nothing is written after its frame, and it is told again
		screen_s *s = start(20000, 60);
		until(s, true, 60);
		s->deaf = true; s->wants = false;
		us_exact264_flow_reset(s->flow);
		for (int n = 0; n < 300; ++n) CHECK(!step(s) && us_exact264_flow_needs_key(s->flow));
		s->deaf = false;
		CHECK(!step(s) && !us_exact264_flow_needs_key(s->flow) && until(s, true, 60) > 0);
		stop(s);
	}
	{ // A picture that would never be whole at this bit rate stays with the encoder, that makes it better
		const uint least = (ldf)SIZE * 8 / US_EXACT264_FLOW_WHOLE / 1000 + 1;
		screen_s *s = start(least - 2, 60);
		CHECK(until(s, true, 600) == -1);
		s->budget = (ldf)least * 1000 / 8 / 60;
		CHECK(step(s) || step(s));
		while (s->flow->ex->held < MBS) CHECK(step(s));
		CHECK(exact(s) && s->ours < 60 * US_EXACT264_FLOW_WHOLE * 1.25); // Only whole blocks go in a frame
		stop(s);
	}
	{ // One frame a second, at the highest bit rate: still not more than a viewer's queue
		screen_s *s = start(20000, 1);
		CHECK(until(s, true, 5) > 0);
		for (int n = 0; n < 30; ++n) { fill(s, 1500); step(s); }
		CHECK(s->ours > 25 && s->most > 500000);
		for (uz i = 0; i < SIZE; ++i) s->raw.data[i] = rnd(); // 3 times a frame's share, but too much for that
		CHECK(!step(s));
		stop(s);
	}
	{ // The lines came later than they should: once is nothing, three times in a row and the timings are not trusted
		screen_s *s = start(20000, 60);
		until(s, true, 60);
		for (int k = 0; k < 4; ++k) {
			s->late = 1;
			CHECK(!step(s) && !s->flow->whole);
			CHECK(until(s, true, 400) > 0 && step(s));
		}
		s->late = 3;
		CHECK(until(s, true, 1000) > 0 && s->late == 0 && s->flow->whole);
		CHECK(step(s) && s->flow->whole);
		s->wasted = 0;
		for (uz i = 0; i < SIZE; ++i) s->raw.data[i] = rnd(); // All there at once, and still not all written for nothing
		CHECK(!step(s) && s->wasted > 0 && s->wasted < s->budget * 3 + W / 16 * 2 * 400);
		us_exact264_flow_reset(s->flow); // The capture is opened again
		CHECK(!s->flow->whole && !step(s) && until(s, true, 400) > 0);
		stop(s);
	}
	{ // A frame that never came is not one that came late
		screen_s *s = start(20000, 60);
		s->gone = 5;
		while (s->gone > 0) CHECK(!step(s) && !s->flow->whole && s->frame < 2000);
		CHECK(!s->flow->whole && until(s, true, 400) > 0);

		// The picture of "no signal" is not the capture's: nothing goes on from it
		s->wants = true;
		step(s);
		for (int n = 0; n < 100; ++n) {
			fake_encode(&s->e, &s->dest, NULL, false);
			us_exact264_flow_encoded(s->flow, &s->dest, NULL, s->budget, s->fps);
			CHECK(!us_exact264_flow_begin(s->flow, &s->dest, &s->raw, s->budget));
		}
		CHECK(until(s, true, 400) >= 18);
		stop(s);
	}
	{ // Something that moves every now and then is not calm: the frames without it do not add up
		screen_s *s = start(20000, 60);
		for (int n = 0; n < 300; ++n) {
			if (n % 12 == 0) for (uz i = 0; i < SIZE; ++i) s->raw.data[i] = rnd();
			CHECK(!step(s));
		}
		CHECK(until(s, true, 60) > 5);
		stop(s);
	}
	{ // Another size, and nobody said so: not one line of it is written from here
		screen_s *s = start(20000, 60);
		CHECK(until(s, true, 60) > 0);
		us_frame_s other = s->raw;
		other.width = W - 16;
		CHECK(!us_exact264_flow_begin(s->flow, &s->dest, &other, s->budget));
		stop(s);
	}
	{ // Two late ones before the capture is opened again and two after it are not four in a row
		screen_s *s = start(20000, 60);
		for (int k = 0; k < 2; ++k) {
			s->late = 2;
			while (s->late > 0) { step(s); CHECK(s->frame < 4000); }
			CHECK(!s->flow->whole);
			us_exact264_flow_reset(s->flow);
		}
		stop(s);
	}
	{ // What was written too much is the encoder's to make up for: it does not count when it is here again
		screen_s *s = start(20000, 60);
		CHECK(until(s, true, 60) > 0);
		fill(s, 150);
		CHECK(step(s) && s->flow->debt > s->budget * 1.5);
		s->wants = true;
		CHECK(!step(s) && s->flow->debt == 0);
		stop(s);
	}
	{ // So few frames that, with the limit that each one has, the picture would take more than 10 s to be exact
		screen_s *s = start(20000, 0.3);
		CHECK(until(s, true, 60) == -1);
		stop(s);
		s = start(20000, 1);
		CHECK(until(s, true, 60) > 0);
		stop(s);
	}
	puts("who writes each frame: ok");
	return 0;
}
