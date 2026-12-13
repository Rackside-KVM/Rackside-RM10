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

void pvshm_touch(void *map, uint64_t now_ms)
{
	__atomic_store_n(&((struct pvshm_header *)map)->client_ts, now_ms, __ATOMIC_RELAXED);
}

bool pvshm_read(const void *map, uint32_t w, uint32_t h, uint32_t *dst, uint64_t min_ts, uint32_t *seq, bool *online)
{
	const struct pvshm_header *hd = hdr(map);
	size_t bytes = (size_t)w * h * 4;
	int i;

	if (hd->width != w || hd->height != h)
		return false;

	for (i = 0; i < TRIES; i++) {
		uint32_t before = __atomic_load_n(&hd->seq, __ATOMIC_ACQUIRE), after;
		uint64_t ts;
		uint32_t on;

		if (!before || (before & 1))
			continue;
		ts = __atomic_load_n(&hd->frame_ts, __ATOMIC_RELAXED);
		on = __atomic_load_n(&hd->online, __ATOMIC_RELAXED);
		memcpy(dst, (const uint8_t *)map + PVSHM_HEADER, bytes);
		__atomic_thread_fence(__ATOMIC_ACQUIRE);
		after = __atomic_load_n(&hd->seq, __ATOMIC_RELAXED);
		if (after != before)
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
