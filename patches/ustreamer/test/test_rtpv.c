// The RTP packets of the Janus plugin, put together again as a browser does (RFC 6184 and RFC 7798),
// should give the same NALUs, in H.264 and in H.265.
//
//   gcc -std=c17 -D_GNU_SOURCE -I$U/janus/src -I$U/src test_rtpv.c $U/janus/src/rtpv.c $U/janus/src/rtp.c
//     $U/src/libs/frame.c $U/src/libs/logging.c -lm -lpthread
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <linux/videodev2.h>

#include "uslibs/types.h"
#include "uslibs/frame.h"
#include "rtp.h"
#include "rtpv.h"

#define CHECK(x) { if (!(x)) { printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); exit(1); } }

static bool _h265;
static u8 _out[1 << 20];
static uz _out_len;
static uint _packets, _marks;
static bool _open;

static void _callback(const us_rtp_s *rtp) {
	const uz hs = (_h265 ? 2 : 1);
	const u8 *const p = rtp->datagram + US_RTP_HEADER_SIZE;
	const uz n = rtp->used - US_RTP_HEADER_SIZE;
	CHECK(rtp->used <= US_RTP_TOTAL_SIZE);
	CHECK(rtp->video && rtp->payload == (_h265 ? US_RTP_H265_PAYLOAD : US_RTP_H264_PAYLOAD));
	CHECK((rtp->datagram[1] & 0x7F) == rtp->payload);
	CHECK(!!(rtp->datagram[1] & 0x80) == rtp->last_of_frame);
	CHECK(rtp->first_of_frame == (_packets == 0));
	++_packets;
	_marks += rtp->last_of_frame;

	const uint type = (_h265 ? ((p[0] >> 1) & 0x3F) : (p[0] & 0x1F));
	if (type != (_h265 ? 49 : 28)) {
		CHECK(!_open);
		memcpy(_out + _out_len, "\0\0\1", 3);
		memcpy(_out + _out_len + 3, p, n);
		_out_len += 3 + n;
		return;
	}
	const u8 fu = p[hs];
	CHECK(n > hs + 1);
	CHECK(!!(fu & 0x80) == !_open); // S only in the first one
	if (fu & 0x80) {
		memcpy(_out + _out_len, "\0\0\1", 3);
		_out_len += 3;
		if (_h265) {
			_out[_out_len++] = (p[0] & 0x81) | ((fu & 0x3F) << 1);
			_out[_out_len++] = p[1];
		} else {
			_out[_out_len++] = (p[0] & 0xE0) | (fu & 0x1F);
		}
	}
	_open = !(fu & 0x40);
	memcpy(_out + _out_len, p + hs + 1, n - hs - 1);
	_out_len += n - hs - 1;
}

int main(void) {
	static const uz sizes[] = {3, 4, 30, US_RTP_TOTAL_SIZE - US_RTP_HEADER_SIZE, US_RTP_TOTAL_SIZE - US_RTP_HEADER_SIZE + 1, 5000, 200000};
	const uint count = sizeof(sizes) / sizeof(sizes[0]);
	static u8 expected[1 << 20];
	for (int codec = 0; codec < 2; ++codec) {
		_h265 = codec;
		us_rtpv_s *const rtpv = us_rtpv_init(_callback, _h265);
		for (uint round = 0; round < 500; ++round) {
			us_frame_s *const frame = us_frame_init();
			uz len = 0;
			frame->format = (_h265 ? V4L2_PIX_FMT_HEVC : V4L2_PIX_FMT_H264);
			us_frame_realloc_data(frame, sizeof(expected));
			const uint nalus = 1 + rand() % 5;
			for (uint i = 0; i < nalus; ++i) {
				const uz size = sizes[rand() % count];
				if (rand() % 2) {
					frame->data[frame->used++] = 0; // 00 00 00 01
				}
				memcpy(frame->data + frame->used, "\0\0\1", 3);
				frame->used += 3;
				u8 *const nalu = frame->data + frame->used;
				for (uz j = 0; j < size; ++j) {
					nalu[j] = 1 + rand() % 255;
				}
				if (_h265) {
					nalu[0] = ((rand() % 41) << 1) | (rand() % 2);
				} else {
					nalu[0] = ((rand() % 4) << 5) | (1 + rand() % 23);
				}
				memcpy(expected + len, "\0\0\1", 3);
				memcpy(expected + len + 3, nalu, size);
				len += 3 + size;
				frame->used += size;
			}
			_out_len = 0;
			_packets = _marks = 0;
			us_rtpv_wrap(rtpv, frame, false);
			CHECK(!_open && _marks == 1);
			CHECK(_out_len == len && !memcmp(_out, expected, len));
			us_frame_destroy(frame);
		}
		us_rtpv_destroy(rtpv);
		printf("%s: ok\n", (_h265 ? "H.265" : "H.264"));
	}
	return 0;
}
