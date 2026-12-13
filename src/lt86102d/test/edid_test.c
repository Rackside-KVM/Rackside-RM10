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
	if (build_rx_edid(cap, true, NULL, out, NULL) || memcmp(out, ref, 256)) { puts("4K EDID differs from the one tested on the Mac"); dump("got", out); fails++; }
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
	if (build_rx_edid(cap, true, mon, out, &hdr) || !hdr) { puts("HDR not passed with the HDR monitor"); fails++; }
	else {
		struct cea c, r;
		cea_parse(out + 128, &c);
		cea_parse(ref + 128, &r);
		const struct cea_block *h = find_ext(&c, 0x06), *k = find_ext(&c, 0x05);
		static const uint8_t want_h[] = { 0x06, 0x0d, 0x01, 0x67, 0x4f, 0x02 }, want_k[] = { 0x05, 0xc3, 0x01 };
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

	/* The monitor's identity and colours; a name from the Identity page wins over the monitor's. */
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
		struct edid_identity mid;
		if (parse_identity("vendor=ACM\nproduct=1\nserial=1\nname=Acme\n", &mid) || apply_identity(out, &mid) ||
		    memcmp(out + at + 5, "Acme\n", 5) || memcmp(out + 0x19, mon + 0x19, 10)) {
			puts("Identity page name does not win over the monitor's"); fails++;
		}
	}

	/* Identity: what the Identity page writes, and files lt86102d must refuse whole. */
	struct edid_identity id;
	if (parse_identity("vendor=ACM\nproduct=1a2b\nserial=4294967295\nname=Acme Display\n", &id)) {
		puts("good identity refused"); fails++;
	} else if (build_rx_edid(cap, true, NULL, out, NULL) || apply_identity(out, &id)) {
		puts("identity not applied"); fails++;
	} else {
		static const uint8_t want[] = { 0x04, 0x6d, 0x2b, 0x1a, 0xff, 0xff, 0xff, 0xff };
		int at = -1;
		for (int i = 0x36; i <= 0x6c; i += 18)
			if (!out[i] && !out[i + 1] && out[i + 3] == 0xfc) at = i;
		if (memcmp(out + 8, want, 8)) { puts("identity codes wrong"); fails++; }
		if (at < 0 || memcmp(out + at + 5, "Acme Display\n", 13)) { puts("monitor name wrong"); fails++; }
		if (!block_sum_ok(out) || memcmp(out + 128, ref + 128, 128)) { puts("identity broke a block"); fails++; }
	}
	if (parse_identity("vendor=ABC\nproduct=0\nserial=0\nname=Thirteen char\n", &id) || strcmp(id.name, "Thirteen char")) {
		puts("13-character name refused"); fails++;
	} else if (build_rx_edid(cap, false, NULL, out, NULL) || apply_identity(out, &id) || !block_sum_ok(out)) {
		puts("identity on the 1080p EDID failed"); fails++;
	}
	static const char *bad[] = {
		"", "vendor=ACM\nproduct=1\nserial=1\n", "vendor=acm\nproduct=1\nserial=1\nname=x\n",
		"vendor=AC\nproduct=1\nserial=1\nname=x\n", "vendor=ACM\nproduct=12345\nserial=1\nname=x\n",
		"vendor=ACM\nproduct=zz\nserial=1\nname=x\n", "vendor=ACM\nproduct=-1\nserial=1\nname=x\n",
		"vendor=ACM\nproduct=1\nserial=4294967296\nname=x\n", "vendor=ACM\nproduct=1\nserial=-1\nname=x\n",
		"vendor=ACM\nproduct=1\nserial=1\nname=Fourteen chars\n", "vendor=ACM\nproduct=1\nserial=1\nname= x\n",
		"vendor=ACM\nproduct=1\nserial=1\nname=a\tb\n", "vendor=ACM\nproduct=1\nserial=1\nname=x\nname=y\n",
		"vendor=ACM\nproduct=1\nserial=1\nname=x\nother=1\n", "vendor=ACM\nproduct=1\nserial=1\nname\n",
	};
	for (size_t i = 0; i < sizeof(bad) / sizeof(*bad); i++)
		if (!parse_identity(bad[i], &id)) { printf("bad identity %zu accepted\n", i); fails++; }
	printf("%s\n", fails ? "FAIL" : "PASS");
	return fails != 0;
}
