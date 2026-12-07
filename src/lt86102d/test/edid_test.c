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

int main(int argc, char **argv)
{
	uint8_t cap[256], mon[256], ref[256], out[256];
	if (argc != 4) { puts("usage: edid_test captura.hex monitor.hex esperado.hex"); return 2; }
	if (load(argv[1], cap) != 256 || load(argv[2], mon) != 256 || load(argv[3], ref) != 256) { puts("load"); return 1; }
	int fails = 0;
	printf("capture chip takes 4K30: %d\n", sink_takes_4k30(cap, 2));
	printf("monitor takes 4K30: %d\n", sink_takes_4k30(mon, 2));
	if (!sink_takes_4k30(mon, 2)) fails++;
	if (build_rx_edid(cap, true, out) || memcmp(out, ref, 256)) { puts("4K EDID differs from the one tested on the Mac"); dump("got", out); fails++; }
	else puts("4K EDID matches the one tested on the Mac");
	if (build_rx_edid(cap, false, out)) { puts("1080p build failed"); fails++; }
	else {
		dump("1080p EDID", out);
		if (!block_sum_ok(out) || !block_sum_ok(out + 128)) { puts("bad checksum"); fails++; }
		if (dtd_khz(out + 0x36) > 165000) { puts("preferred timing above 165 MHz"); fails++; }
		if (sink_takes_4k30(out, 2)) { puts("1080p EDID still offers 4K30"); fails++; }
	}
	printf("%s\n", fails ? "FAIL" : "PASS");
	return fails != 0;
}
