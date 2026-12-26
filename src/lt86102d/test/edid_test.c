/* Offline test of the EDID policy with EDIDs captured from the RM10 (capture chip and a 4K monitor). */
#define LT86102D_TEST
#include "../lt86102d.c"

static int hex(const char *s, uint8_t *out)
{
	int n = 0;
	for (; s[0] && s[1]; s += 2)
		sscanf(s, "%2hhx", &out[n++]);
	return n;
}

/* find_ext on the CEA block of an EDID. */
static const struct cea_block *find_ext_in(const uint8_t edid[256], uint8_t ext)
{
	static struct cea c;
	cea_parse(edid + 128, &c);
	return find_ext(&c, ext);
}

static int load(const char *path, uint8_t *out)
{
	char buf[1024]; FILE *f = fopen(path, "r");
	if (!f || !fgets(buf, sizeof(buf), f)) return -1;
	fclose(f);
	buf[strcspn(buf, "\n")] = 0;
	return hex(buf, out);
}

static void dump(const char *name, const uint8_t *e)
{
	printf("%s\n", name);
	for (int i = 0; i < 256; i += 32) {
		for (int j = 0; j < 32; j++) printf("%02x", e[i + j]);
		printf("\n");
	}
}

/* True when the HDMI VSDB of the EDID's CEA block declares any deep colour (DC_48, 36, 30 bit, Y444). */
static bool deep_colour(const uint8_t edid[256])
{
	struct cea c;
	cea_parse(edid + 128, &c);
	for (int n = 0; n < c.nblocks; n++)
		if (is_hdmi_vsdb(&c.b[n]) && c.b[n].len >= 6 && (c.b[n].data[5] & 0x78))
			return true;
	return false;
}

int main(int argc, char **argv)
{
	uint8_t cap[256], mon[256], ref[256], out[256];
	if (argc != 4) { puts("usage: edid_test capture.hex monitor.hex expected.hex"); return 2; }
	if (load(argv[1], cap) != 256 || load(argv[2], mon) != 256 || load(argv[3], ref) != 256) { puts("load"); return 1; }
	int fails = 0;
	printf("capture chip takes 4K30: %d\n", sink_takes_4k30(cap, 2));
	printf("monitor takes 4K30: %d\n", sink_takes_4k30(mon, 2));
	if (!sink_takes_4k30(mon, 2)) fails++;
	/* cap as the monitor: one that takes 4K30 and nothing faster. */
	if (build_rx_edid(cap, true, cap, out, NULL) || memcmp(out, ref, 256)) { puts("4K EDID differs from the one tested on the Mac"); dump("got", out); fails++; }
	else puts("4K EDID matches the one tested on the Mac");
	if (build_rx_edid(cap, false, NULL, out, NULL)) { puts("1080p build failed"); fails++; }
	else {
		dump("1080p EDID", out);
		if (!block_sum_ok(out) || !block_sum_ok(out + 128)) { puts("bad checksum"); fails++; }
		if (dtd_khz(out + 0x36) > 165000) { puts("preferred timing above 165 MHz"); fails++; }
		if (sink_takes_4k30(out, 2)) { puts("1080p EDID still offers 4K30"); fails++; }
	}
	/* HDR: the monitor's HDR and colorimetry blocks pass to the computer, its deep colour does not. */
	bool hdr = false;
	uint8_t mon30[256];                      /* the monitor without the fast modes */
	{
		struct cea m;
		memcpy(mon30, mon, 256);
		cea_parse(mon30 + 128, &m);
		for (int n = 0; n < m.nblocks; n++) {
			struct cea_block *b = &m.b[n];
			if (b->tag == 0xe0 && (b->data[0] == 0x0e || b->data[0] == 0x0f))
				b->len = 1, b->data[0] = 0x00;
			for (int k = 0; b->tag == 0x40 && k < b->len; k++)
				if (svd_vic(b->data[k]) == 97 || svd_vic(b->data[k]) == 63)
					b->data[k] = 16;
		}
		static const uint8_t none[18] = { 0, 0, 0, 0x10 };
		for (int i = 0x36; i <= 0x6c; i += 18)
			if (!memcmp(mon30 + i, dtd_1440p60, 12))
				memcpy(mon30 + i, none, 18);
		if (cea_build(&m, mon30 + 128)) { puts("could not build the monitor without fast modes"); fails++; }
	}
	if (build_rx_edid(cap, true, mon30, out, &hdr) || !hdr) { puts("HDR not passed with the HDR monitor"); fails++; }
	else {
		struct cea c, r;
		cea_parse(out + 128, &c);
		cea_parse(ref + 128, &r);
		const struct cea_block *h = find_ext(&c, 0x06), *k = find_ext(&c, 0x05);
		static const uint8_t want_h[] = { 0x06, 0x05, 0x01, 0x67, 0x4f, 0x02 }, want_k[] = { 0x05, 0xc3, 0x01 };
		int vsdb = -1;
		for (int n = 0; n < c.nblocks; n++)
			if (is_hdmi_vsdb(&c.b[n])) vsdb = n;
		if (!h || h->len != 6 || memcmp(h->data, want_h, 6)) { puts("HDR block wrong"); fails++; }
		if (!k || k->len != 3 || memcmp(k->data, want_k, 3)) { puts("colorimetry block wrong"); fails++; }
		if (vsdb < 0) { puts("no HDMI VSDB"); fails++; }
		else if (c.b[vsdb].len >= 6 && (c.b[vsdb].data[5] & 0x78)) { puts("deep colour declared"); fails++; }
		if (c.ndtd != r.ndtd) { puts("HDR pushed out a timing"); fails++; }
		if (!block_sum_ok(out + 128) || memcmp(out, ref, 128)) { puts("HDR broke a block"); fails++; }
		if (sink_takes_4k30(out, 2) != sink_takes_4k30(ref, 2)) { puts("HDR changed 4K30"); fails++; }
	}
	if (build_rx_edid(cap, false, mon, out, &hdr) || !hdr || !block_sum_ok(out + 128)) { puts("HDR at 1080p failed"); fails++; }
	else if (deep_colour(out)) { puts("deep colour declared at 1080p"); fails++; }
	/* A monitor whose HDR or colorimetry block is not the size CTA-861 gives is a monitor without HDR. */
	{
		static const struct { uint8_t ext, len; const char *what; } bad_blocks[] = {
			{ 0x06, 2, "HDR block too short" }, { 0x06, 1, "HDR block with only its tag" },
			{ 0x05, 2, "colorimetry block too short" }, { 0x05, 1, "colorimetry block with only its tag" },
		};
		for (size_t t = 0; t < sizeof(bad_blocks) / sizeof(bad_blocks[0]); t++) {
			uint8_t m2[256];
			memcpy(m2, mon, 256);
			struct cea mc;
			cea_parse(m2 + 128, &mc);
			struct cea_block *b = (struct cea_block *)find_ext(&mc, bad_blocks[t].ext);
			if (!b) { puts("fixture has no block to make wrong"); fails++; continue; }
			while (b->len < bad_blocks[t].len)
				b->data[b->len++] = 0xff;
			b->len = bad_blocks[t].len;
			if (cea_build(&mc, m2 + 128)) { printf("fixture does not fit: %s\n", bad_blocks[t].what); fails++; continue; }
			for (int k = 0; k < 2; k++) {
				hdr = true;
				if (build_rx_edid(cap, k == 0, m2, out, &hdr) || hdr || !block_sum_ok(out + 128) ||
				    find_ext_in(out, 0x06) || find_ext_in(out, 0x05)) {
					printf("HDR offered with a malformed monitor block: %s\n", bad_blocks[t].what); fails++;
				}
			}
		}
		/* Sizes that pass: HDR 3 to 6 as they are, longer cut to 6; colorimetry 3, longer cut to 3. Only the
		   monitor's own first bytes reach the computer, never the bytes past the defined ones. */
		static const struct { uint8_t ext, len, want; } good_blocks[] = {
			{ 0x06, 3, 3 }, { 0x06, 4, 4 }, { 0x06, 5, 5 }, { 0x06, 6, 6 }, { 0x06, 7, 6 }, { 0x06, 8, 6 }, { 0x06, 31, 6 },
			{ 0x05, 3, 3 }, { 0x05, 4, 3 }, { 0x05, 31, 3 },
		};
		for (size_t t = 0; t < sizeof(good_blocks) / sizeof(good_blocks[0]); t++) {
			uint8_t m2[256];
			memcpy(m2, mon, 256);
			struct cea mc;
			cea_parse(m2 + 128, &mc);
			struct cea_block *b = (struct cea_block *)find_ext(&mc, good_blocks[t].ext);
			if (!b) { puts("fixture has no block to resize"); fails++; continue; }
			while (b->len < good_blocks[t].len)
				b->data[b->len++] = 0xa5;
			b->len = good_blocks[t].len;
			uint8_t first[31];
			memcpy(first, b->data, sizeof(first));
			if (cea_build(&mc, m2 + 128)) { printf("fixture does not fit: ext %02x len %d\n", good_blocks[t].ext, good_blocks[t].len); fails++; continue; }
			hdr = false;
			if (build_rx_edid(cap, true, m2, out, &hdr) || !hdr || !block_sum_ok(out + 128)) {
				printf("block refused: ext %02x len %d\n", good_blocks[t].ext, good_blocks[t].len); fails++; continue;
			}
			const struct cea_block *o = find_ext_in(out, good_blocks[t].ext);
			if (good_blocks[t].ext == 0x06 && good_blocks[t].want > 1)
				first[1] &= 0x05; /* only SDR and PQ pass */
			if (!o || o->len != good_blocks[t].want || memcmp(o->data, first, good_blocks[t].want)) {
				printf("block not copied as the monitor's first bytes: ext %02x len %d\n", good_blocks[t].ext, good_blocks[t].len); fails++;
			}
		}
		/* EOTF byte: only SDR (bit 0) and PQ (bit 2) pass, never HLG; no PQ is a monitor without HDR. */
		static const struct { uint8_t eotf, want; } eotfs[] = {
			{ 0x0d, 0x05 }, { 0x0f, 0x05 }, { 0x05, 0x05 }, { 0x04, 0x04 }, { 0x0c, 0x04 }, { 0x06, 0x04 },
			{ 0x08, 0 }, { 0x09, 0 }, { 0x03, 0 }, { 0x02, 0 }, { 0x01, 0 }, { 0x00, 0 },
		};
		for (size_t t = 0; t < sizeof(eotfs) / sizeof(eotfs[0]); t++) {
			uint8_t m2[256];
			memcpy(m2, mon, 256);
			struct cea mc;
			cea_parse(m2 + 128, &mc);
			struct cea_block *b = (struct cea_block *)find_ext(&mc, 0x06);
			if (!b || b->len < 3) { puts("fixture has no HDR block"); fails++; continue; }
			b->data[1] = eotfs[t].eotf;
			if (cea_build(&mc, m2 + 128)) { puts("fixture does not fit: EOTF"); fails++; continue; }
			hdr = false;
			int r = build_rx_edid(cap, true, m2, out, &hdr);
			const struct cea_block *o = find_ext_in(out, 0x06);
			if (r || !block_sum_ok(out + 128) || (eotfs[t].want ? !hdr || !o || o->data[1] != eotfs[t].want : hdr || o)) {
				printf("EOTF 0x%02x not passed as 0x%02x\n", eotfs[t].eotf, eotfs[t].want); fails++;
			}
		}
		/* HDR with no colorimetry block in the monitor: HDR is passed, and no colorimetry appears. */
		{
			uint8_t m2[256];
			memcpy(m2, mon, 256);
			struct cea mc;
			cea_parse(m2 + 128, &mc);
			for (int n = 0; n < mc.nblocks; n++)
				if (mc.b[n].tag == 0xe0 && mc.b[n].data[0] == 0x05) {
					memmove(&mc.b[n], &mc.b[n + 1], (size_t)(mc.nblocks - n - 1) * sizeof(mc.b[0]));
					mc.nblocks--;
					break;
				}
			hdr = false;
			if (find_ext(&mc, 0x05) || cea_build(&mc, m2 + 128) || build_rx_edid(cap, true, m2, out, &hdr) || !hdr ||
			    !find_ext_in(out, 0x06) || find_ext_in(out, 0x05) || !block_sum_ok(out + 128)) {
				puts("HDR without a colorimetry block wrong"); fails++;
			}
		}
	}
	/* A capture chip firmware that declares deep colour itself: removed too, at 4K and at 1080p. */
	{
		uint8_t cap_dc[256];
		memcpy(cap_dc, cap, 256);
		struct cea cc;
		cea_parse(cap_dc + 128, &cc);
		for (int n = 0; n < cc.nblocks; n++)
			if (is_hdmi_vsdb(&cc.b[n])) {
				while (cc.b[n].len < 6)
					cc.b[n].data[cc.b[n].len++] = 0;
				cc.b[n].data[5] |= 0x78;
			}
		if (cea_build(&cc, cap_dc + 128)) { puts("could not build the deep colour fixture"); fails++; }
		if (!deep_colour(cap_dc)) { puts("deep colour fixture has no deep colour"); fails++; }
		for (int k = 0; k < 2; k++)
			if (build_rx_edid(cap_dc, k == 0, mon, out, &hdr) || deep_colour(out)) {
				printf("capture chip's deep colour passed (%s)\n", k == 0 ? "4K" : "1080p");
				fails++;
			}
	}
	if (build_rx_edid(cap, true, cap, out, &hdr) || hdr || memcmp(out, ref, 256)) { puts("HDR offered for a monitor without it"); fails++; }

	/* The fast modes: each only if the monitor takes it; with no monitor, 1080p120 alone. */
	{
		struct cea c;
		hdr = false;
		if (build_rx_edid(cap, true, NULL, out, NULL)) { puts("no monitor: no EDID"); fails++; }
		cea_parse(out + 128, &c);
		if (sink_takes_4k60_420(&c) || find_ext(&c, 0x0e) || !sink_takes_1080p120(&c) || !sink_takes_4k30(out, 2) ||
		    !block_sum_ok(out) || !block_sum_ok(out + 128)) {
			puts("no monitor: not 4K30 and 1080p120 alone"); fails++;
		}
		if (build_rx_edid(cap, true, mon, out, NULL)) { puts("fast modes: no EDID"); fails++; }
		cea_parse(out + 128, &c);
		const struct cea_block *y420 = find_ext(&c, 0x0e);
		int hf = -1, vsdb = -1;
		for (int n = 0; n < c.nblocks; n++) {
			if (is_hf_vsdb(&c.b[n])) hf = n;
			if (is_hdmi_vsdb(&c.b[n])) vsdb = n;
		}
		if (!y420 || y420->len != 2 || y420->data[1] != 97 || hf != vsdb + 1 || !sink_takes_1080p120(&c)) {
			puts("fast modes not offered as they should"); fails++;
		}
		if (hf >= 0 && (c.b[hf].len != 7 || c.b[hf].data[4] || c.b[hf].data[5] || c.b[hf].data[6])) {
			puts("the HDMI Forum block asks for more than 340 MHz, scrambling or deep colour"); fails++;
		}
		if (deep_colour(out) || !block_sum_ok(out) || !block_sum_ok(out + 128)) { puts("fast modes broke the EDID"); fails++; }
		if (memcmp(out + 0x36, ref + 0x36, 18)) { puts("fast modes changed the preferred timing"); fails++; }
		for (int i = 0x36; i <= 0x6c; i += 18)
			if (!out[i] && !out[i + 1] && out[i + 3] == 0xfd && (out[i + 6] < 120 || out[i + 8] < 135 || out[i + 9] < 60)) {
				puts("range limits below the fast modes"); fails++;
			}

		/* This monitor takes both, and its HDR still fits. */
		if (build_rx_edid(cap, true, mon, out, &hdr) || !hdr) { puts("fast modes pushed HDR out"); fails++; }
		cea_parse(out + 128, &c);
		if (!sink_takes_4k60_420(&c) || !sink_takes_1080p120(&c) || !find_ext(&c, 0x06)) { puts("fast modes not offered with this monitor"); fails++; }
		if (!block_sum_ok(out) || !block_sum_ok(out + 128)) { puts("fast modes and HDR broke the EDID"); fails++; }

		/* 1440p60, whole and once, next to HDR and with 4K30 still the preferred one; not with a monitor that has it
		 * with another timing. */
		int at = 0;
		for (int n = 0; n < c.ndtd; n++)
			at += !memcmp(c.dtd[n], dtd_1440p60, 18);
		if (at != 1 || cea_size(&c) > 127 || memcmp(out + 0x36, ref + 0x36, 18)) { puts("1440p60 not offered as it should"); fails++; }
		if (dtd_khz(dtd_1440p60) != 241500 || dtd_hactive(dtd_1440p60) != 2560 || dtd_vactive(dtd_1440p60) != 1440) {
			puts("1440p60: wrong timing"); fails++;
		}
		uint8_t other[256];
		memcpy(other, mon, 256);
		for (int i = 0x36; i <= 0x6c; i += 18)
			if (!memcmp(other + i, dtd_1440p60, 12))
				other[i + 3]++;
		if (!sink_takes_1440p60(mon) || sink_takes_1440p60(other) || sink_takes_1440p60(mon30) || sink_takes_1440p60(cap)) {
			puts("1440p60: the wrong monitors"); fails++;
		}

		/* A monitor with none of them (the capture chip's own EDID): nothing changes. */
		if (build_rx_edid(cap, true, cap, out, NULL) || memcmp(out, ref, 256)) { puts("fast modes offered to a monitor without them"); fails++; }

		/* A monitor without 4K that takes 1080p120: that one alone, with its clock and no 4K format. */
		if (build_rx_edid(cap, false, mon, out, NULL)) { puts("1080p120 without 4K: no EDID"); fails++; }
		cea_parse(out + 128, &c);
		if (!sink_takes_1080p120(&c) || sink_clock(&c) < CLOCK_300MHZ || sink_takes_4k60_420(&c) || find_ext(&c, 0x0e) ||
		    sink_takes_4k30(out, 2)) {
			puts("1080p120 without 4K: not that alone"); fails++;
		}
		for (int n = 0; n < c.nblocks; n++)
			for (int k = 0; c.b[n].tag == 0x40 && k < c.b[n].len; k++)
				if (vic_above_165mhz(svd_vic(c.b[n].data[k])) && svd_vic(c.b[n].data[k]) != 63) {
					puts("1080p120 without 4K: another format above 165 MHz"); fails++;
				}
		for (int i = 0x36; i <= 0x6c; i += 18)
			if (!out[i] && !out[i + 1] && out[i + 3] == 0xfd && (out[i + 6] < 120 || out[i + 8] < 135 || out[i + 9] != 30)) {
				puts("1080p120 without 4K: wrong range limits"); fails++;
			}
		if (!block_sum_ok(out) || !block_sum_ok(out + 128)) { puts("1080p120 without 4K broke the EDID"); fails++; }

		/* A 1440p monitor of HDMI 1.4 (no 4K, no 1080p120): 1440p60 alone, with its clock. */
		uint8_t m1440[256];
		struct cea q;
		memcpy(m1440, mon30, 256);
		for (int i = 0x36; i <= 0x6c; i += 18)
			if (!memcmp(mon + i, dtd_1440p60, 12))
				memcpy(m1440 + i, dtd_1440p60, 18);
		cea_parse(m1440 + 128, &q);
		for (int n = 0; n < q.nblocks; n++) {
			if (is_hdmi_vsdb(&q.b[n]) && q.b[n].len >= 7)
				q.b[n].data[6] = 0x32;
			if (is_hf_vsdb(&q.b[n]))
				q.b[n].data[0] = 0;
		}
		if (cea_build(&q, m1440 + 128) || build_rx_edid(cap, false, m1440, out, NULL)) { puts("1440p monitor: no EDID"); fails++; }
		cea_parse(out + 128, &c);
		if (!sink_takes_1440p60(out) || sink_clock(&c) >= 0x32 || sink_takes_1080p120(&c) || sink_takes_4k30(out, 2) ||
		    dtd_khz(out + 0x36) > 165000 || !block_sum_ok(out) || !block_sum_ok(out + 128)) {
			puts("1440p monitor: not 1440p60 alone"); fails++;
		}
		for (int i = 0x36; i <= 0x6c; i += 18)       /* 241.5 MHz: 250 in the range limits */
			if (!out[i] && !out[i + 1] && out[i + 3] == 0xfd && out[i + 9] != 25) {
				printf("1440p monitor: range limits of %d0 MHz\n", out[i + 9]); fails++;
			}

		/* One limited to 165 MHz, whatever formats it lists, and one that could not be read: nothing changes. */
		struct cea slow;
		uint8_t m165[256];
		memcpy(m165, mon, 256);
		cea_parse(m165 + 128, &slow);
		for (int n = 0; n < slow.nblocks; n++) {
			if (is_hdmi_vsdb(&slow.b[n]) && slow.b[n].len >= 7)
				slow.b[n].data[6] = 0x21;
			if (is_hf_vsdb(&slow.b[n]))
				slow.b[n].data[0] = 0;       /* some other vendor's */
		}
		if (cea_build(&slow, m165 + 128)) { puts("could not build the 165 MHz fixture"); fails++; }
		for (int k = 0; k < 2; k++) {
			bool bad = build_rx_edid(cap, false, k ? NULL : m165, out, NULL);
			cea_parse(out + 128, &c);
			for (int n = 0; n < c.nblocks; n++)
				for (int j = 0; c.b[n].tag == 0x40 && j < c.b[n].len; j++)
					bad |= vic_above_165mhz(svd_vic(c.b[n].data[j]));
			bad |= c.ndtd && sink_takes_1440p60(out);
			if (bad || find_ext(&c, 0x0e) || sink_clock(&c) >= CLOCK_300MHZ) {
				printf("fast modes offered to %s\n", k ? "an unknown monitor" : "a monitor of 165 MHz"); fails++;
			}
		}

		/* What the monitor lists is offered only up to the clock it says: HDMI 1.4's block, or HDMI Forum's when that
		 * one has a clock (above 340 MHz). The Forum block alone, with none, says nothing. */
		static const struct { uint8_t clock, forum; bool k4, p120, q60; } clocks[] = {
			{ 0x21, 0x00, false, false, false }, { 0x2d, 0x00, false, false, false }, { 0x30, 0x00, false, false, false },
			{ 0x31, 0x00, false, false, true }, { 0x32, 0x00, false, false, true }, { 0x3b, 0x00, false, false, true },
			{ 0x3c, 0x00, true, true, true }, { 0x44, 0x00, true, true, true }, { 0x21, 0x78, true, true, true },
		};
		for (size_t t = 0; t < sizeof(clocks) / sizeof(clocks[0]); t++) {
			uint8_t m2[256];
			struct cea mc;
			int seen = 0;
			memcpy(m2, mon, 256);
			cea_parse(m2 + 128, &mc);
			for (int n = 0; n < mc.nblocks; n++) {
				if (is_hdmi_vsdb(&mc.b[n]) && mc.b[n].len >= 7)
					mc.b[n].data[6] = clocks[t].clock, seen |= 1;
				if (is_hf_vsdb(&mc.b[n]) && mc.b[n].len >= 5)
					mc.b[n].data[4] = clocks[t].forum, seen |= 2;
			}
			bool k30 = false, bad = seen != 3 || cea_build(&mc, m2 + 128);
			if (!bad) {
				k30 = sink_takes_4k30(m2, 2);
				bad = build_rx_edid(cap, k30, m2, out, NULL);
			}
			cea_parse(out + 128, &c);
			if (bad || k30 != clocks[t].k4 || sink_takes_4k60_420(&c) != clocks[t].k4 || sink_takes_1080p120(&c) != clocks[t].p120 ||
			    sink_takes_1440p60(out) != clocks[t].q60) {
				printf("a monitor of %d MHz (%d in the Forum block): the wrong modes\n", clocks[t].clock * 5, clocks[t].forum * 5);
				fails++;
			}
		}

		/* 1440p60 with any other clock, size, blanking or porch is another timing. */
		for (int k = 0; k < 12; k++) {
			uint8_t m2[256];
			memcpy(m2, mon, 256);
			for (int i = 0x36; i <= 0x6c; i += 18)
				if (!memcmp(mon + i, dtd_1440p60, 12))
					m2[i + k] ^= 0x01;
			if (sink_takes_1440p60(m2)) { printf("1440p60 taken with another byte %d\n", k); fails++; }
		}

		/* The map of 4:2:0 formats: empty means every format, a bit off means not that one. */
		struct cea f = { .nblocks = 2, .b = { { 0x40, 3, { 16, 97, 63 } }, { 0xe0, 2, { 0x0f, 0x05 } } } };
		if (sink_takes_4k60_420(&f)) { puts("4:2:0 map: a format not in it was taken"); fails++; }
		f.b[1].data[1] = 0x02;
		if (!sink_takes_4k60_420(&f)) { puts("4:2:0 map: a format in it was not taken"); fails++; }
		f.b[1].len = 1;
		if (!sink_takes_4k60_420(&f)) { puts("4:2:0 map: empty does not mean all"); fails++; }
		f.nblocks = 1;
		if (sink_takes_4k60_420(&f)) { puts("4K60 with no 4:2:0 taken for one with it"); fails++; }

		/* No room left: nothing is half added. */
		struct cea full = { .nblocks = 2, .b = { { 0x60, 8, { 0x03, 0x0c, 0x00 } }, { 0xe0, 31, { 0x00 } } }, .ndtd = 4 }, was = full;
		if (add_4k60_420(&full) || memcmp(&full, &was, sizeof(full))) { puts("4K60 added where it does not fit"); fails++; }
		if (add_1440p60(&full) || memcmp(&full, &was, sizeof(full))) { puts("1440p60 added where it does not fit"); fails++; }
		struct cea many = { .nblocks = 1, .b = { { 0x60, 8, { 0x03, 0x0c, 0x00 } } }, .ndtd = 6 }, six = many;
		if (add_1440p60(&many) || memcmp(&many, &six, sizeof(many))) { puts("a seventh timing added"); fails++; }

		/* Less and less room in the capture chip's EDID: 1440p60 goes before HDR does, and nothing else breaks. */
		int only_hdr = 0;
		for (int pad = 2; pad < 96; pad++) {
			uint8_t tight[256];
			struct cea tc;
			memcpy(tight, cap, 256);
			cea_parse(tight + 128, &tc);
			for (int left = pad; left >= 2; left -= 1 + tc.b[tc.nblocks - 1].len) /* blocks of nothing known */
				tc.b[tc.nblocks++] = (struct cea_block){
					.tag = 0xe0, .len = (uint8_t)(left > 33 ? 30 : left > 32 ? 31 : left - 1), .data = { 0x11 } };
			if (cea_size(&tc) > 127 || cea_build(&tc, tight + 128))
				break;
			hdr = false;
			if (build_rx_edid(tight, true, mon, out, &hdr) || !block_sum_ok(out) || !block_sum_ok(out + 128)) {
				printf("%d bytes less room: no EDID\n", pad); fails++; continue;
			}
			bool q60 = sink_takes_1440p60(out);
			if (q60 && !hdr) { printf("%d bytes less room: 1440p60 took the place of HDR\n", pad); fails++; }
			only_hdr += hdr && !q60;
		}
		if (!only_hdr) { puts("the room was never short of 1440p60 alone"); fails++; }
	}

	/* The monitor's identity and colours. */
	memcpy(out, ref, 256);
	apply_monitor(out, mon);
	{
		int at = -1;
		for (int i = 0x36; i <= 0x6c; i += 18)
			if (!out[i] && !out[i + 1] && out[i + 3] == 0xfc) at = i;
		if (memcmp(out + 8, mon + 8, 10) || out[0x17] != mon[0x17] || memcmp(out + 0x19, mon + 0x19, 10)) {
			puts("monitor identity or colours not copied"); fails++;
		}
		if (at < 0 || memcmp(out + at + 5, "AORUS FO32U2P", 13)) { puts("monitor name not copied"); fails++; }
		if (!block_sum_ok(out) || memcmp(out + 128, ref + 128, 128) || memcmp(out + 0x36, ref + 0x36, 18)) {
			puts("monitor copy broke the EDID or its timings"); fails++;
		}
	}

	/* A monitor name that is not text (a control character, bytes after the padding, no text) is not copied:
	   the computer keeps the capture chip's own name. */
	{
		static const struct { uint8_t raw[13]; bool ok; const char *want; } names[] = {
			{ { 'A', 'c', 'm', 'e', 0x0a, ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, true, "Acme\n        " },
			{ { 'P', 'M', '-', '1', '6', 0x0a, 0, 0, 0, 0, 0, 0, 0 }, true, "PM-16\n       " },
			{ { 'A', 'c', 0x1b, 'e', 0x0a, ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, false, NULL },
			{ { 'A', 'c', 'm', 'e', 0x80, ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, false, NULL },
			{ { 'A', 'c', 'm', 'e', 0x0a, 'x', ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, false, NULL },
			{ { 0x0a, ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, false, NULL },
			{ { 'P', 'M', '-', '1', '6', 0, 0, 0, 0, 0, 0, 0, 0 }, true, "PM-16\n       " },
			{ { 'A', 'c', 'm', 'e', 0, 0, ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, true, "Acme\n        " },
			{ { 'A', 'c', 'm', 'e', 0, 'x', ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, false, NULL },
			{ { ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, false, NULL },
			{ { ' ', 0x0a, ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ', ' ' }, false, NULL },
			{ { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 }, false, NULL },
			{ { 'T', 'h', 'i', 'r', 't', 'e', 'e', 'n', ' ', 'c', 'h', 'a', 'r' }, true, "Thirteen char" },
		};
		for (size_t t = 0; t < sizeof(names) / sizeof(names[0]); t++) {
			uint8_t m2[256], e2[256];
			memcpy(m2, mon, 256);
			memcpy(e2, ref, 256);
			int at = -1, to = -1;
			for (int i = 0x36; i <= 0x6c; i += 18) {
				if (!m2[i] && !m2[i + 1] && m2[i + 3] == 0xfc) at = i;
				if (!e2[i] && !e2[i + 1] && e2[i + 3] == 0xfc) to = i;
			}
			if (at < 0 || to < 0) { puts("fixture has no monitor name"); fails++; break; }
			memcpy(m2 + at + 5, names[t].raw, 13);
			apply_monitor(e2, m2);
			bool same_as_chip = !memcmp(e2 + to + 5, ref + to + 5, 13);
			if (names[t].ok ? memcmp(e2 + to + 5, names[t].want, 13) : !same_as_chip) {
				printf("monitor name case %zu wrong\n", t); fails++;
			}
			if (!block_sum_ok(e2)) { printf("monitor name case %zu broke the checksum\n", t); fails++; }
		}
	}

	printf("%s\n", fails ? "FAIL" : "PASS");
	return fails != 0;
}
