#include "pvshm.h"

#include <string.h>

#define TRIES 4

static const struct pvshm_header *hdr(const void *map)
{
	return map;
}

bool pvshm_valid(const void *map, size_t size, uint32_t w, uint32_t h)
{
	const struct pvshm_header *hd = hdr(map);

	if (!map || size < PVSHM_HEADER || memcmp(hd->magic, PVSHM_MAGIC, sizeof(hd->magic)))
		return false;
	if (__atomic_load_n(&hd->version, __ATOMIC_RELAXED) != PVSHM_VERSION || hd->header_size != PVSHM_HEADER)
		return false;
	return hd->width == w && hd->height == h && size >= PVSHM_HEADER + (size_t)w * h * 4;
}

bool pvshm_file_ok(const struct stat *st, uid_t owner, size_t need)
{
	/* Not one anybody but the owner can write (a mode is not trusted for the rest, but this is cheap) */
	return S_ISREG(st->st_mode) && !(st->st_mode & (S_IWGRP | S_IWOTH)) && st->st_nlink == 1 && st->st_uid == owner &&
	       st->st_size >= 0 && (size_t)st->st_size >= need;
}

void (*pvshm_between_hook)(void *map);

uint32_t pvshm_seq_begin(const void *map)
{
	uint32_t seq = __atomic_load_n(&hdr(map)->seq, __ATOMIC_ACQUIRE);

	return (seq & 1) ? 0 : seq;
}

bool pvshm_seq_same(const void *map, uint32_t seq)
{
	__atomic_thread_fence(__ATOMIC_ACQUIRE);
	return __atomic_load_n(&hdr(map)->seq, __ATOMIC_RELAXED) == seq;
}

bool pvshm_read(const void *map, uint32_t w, uint32_t h, uint32_t *dst, uint64_t min_ts, uint32_t *seq, bool *online)
{
	const struct pvshm_header *hd = hdr(map);
	size_t bytes = (size_t)w * h * 4;
	int i;

	if (hd->width != w || hd->height != h)
		return false;
	for (i = 0; i < TRIES; i++) {
		uint32_t before = pvshm_seq_begin(map);
		uint64_t ts;
		uint32_t on;

		if (!before)
			continue;
		ts = __atomic_load_n(&hd->frame_ts, __ATOMIC_RELAXED);
		on = __atomic_load_n(&hd->online, __ATOMIC_RELAXED);
		memcpy(dst, (const uint8_t *)map + PVSHM_HEADER, bytes);
		if (pvshm_between_hook)
			pvshm_between_hook((void *)map);
		if (!pvshm_seq_same(map, before))
			continue;
		if (ts < min_ts)
			return false;
		*seq = before;
		if (online)
			*online = on != 0;
		return true;
	}
	return false;
}

unsigned pv_step(uint64_t now, bool have_map, bool got_new, uint64_t last_new, uint64_t opened)
{
	unsigned act = 0;

	if (have_map) {
		if (got_new)
			act |= PV_PUBLISH;
		else if (now - (last_new > opened ? last_new : opened) >= PV_STALE_MS)
			act |= PV_REOPEN;
	}
	if (!(act & PV_PUBLISH) && now - last_new >= PV_FALLBACK_MS)
		act |= PV_FALLBACK;
	return act;
}

bool pvshm_same_file(const struct stat *mapped, const struct stat *now)
{
	return mapped->st_dev == now->st_dev && mapped->st_ino == now->st_ino;
}
