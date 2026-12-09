/*
 * /init of both boot images. Mounts the system image from a file on the userdata partition:
 *
 *   /dev/mmcblk0p8 (ext4)  ->  a system image (squashfs, read-only, loop)
 *   + tmpfs upper layer    ->  overlay, which becomes /
 *
 * The upper layer is in RAM, so every boot starts from the image. The userdata partition stays
 * mounted at /userdata for what must persist. On any failure it logs to the kernel log and reboots.
 *
 * Built twice:
 *   development (recovery partition): /system/rootfs.squashfs; a plain reboot leaves this path.
 *   SLOTS (boot partition): two images, /system/os/a.squashfs and b.squashfs, and a state file:
 *
 *     active=a    the image that booted and was confirmed
 *     trial=b     an image installed and not yet confirmed (os-slot install)
 *     tried=1     the trial was booted once already
 *     failed=b    the last trial that did not get confirmed
 *
 *   A trial boots once. Confirming it (os-slot commit, once the system is up) makes it active; any
 *   reboot before that, by hand, by the 10-minute guard, a kernel panic or the watchdog, boots the
 *   active image again and records the trial as failed. An image that does not mount is skipped for
 *   the other one, then for the development image.
 *
 *   The boot partition follows the slot (boot_sync): each image carries its own boot.img
 *   (/usr/share/rm10/boot.img: kernel, device tree, this initramfs). After mounting a slot, /init compares
 *   the boot partition with that slot's boot image (the FIT header, which holds the SHA-256 of each part)
 *   and, when they differ, writes the slot's one and restarts, before a trial counts as tried. An image
 *   without its own boot.img (built before this) uses the copy saved as os/boot-<slot>.img, if any; the
 *   boot partition is saved there before it is replaced. So a trial that fails, or a rollback, gets its
 *   own kernel back. A kernel that crashes before /init runs is not covered: the way out is the vendor's
 *   U-Boot recovery.
 *
 *   Bridge (boot_bridge_check): a system booted by an older /init, which does not follow the slot, writes
 *   its boot.img itself (boot-sync) and leaves os/boot-bridge, a trial of the new kernel: the first start
 *   marks it tried, a second start before boot-sync confirms it puts the saved boot partition back.
 *
 *   Install image: flashed through the vendor's U-Boot web recovery, the system image arrives in the
 *   rootfs partition (the vendor's system lived there). When that partition holds one of our images
 *   (it mounts and has os-slot) not copied yet, it is copied into the slot that is not active and
 *   becomes the active one: the owner chose it by flashing it. The vendor's own rootfs never qualifies.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/loop.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <unistd.h>

#define DATA_DEV   "/dev/mmcblk0p8"
#define IMAGE      "/userdata/system/rootfs.squashfs"
#define OS_DIR     "/userdata/system/os"
#define STATE      OS_DIR "/state"
#define ROOTFS_DEV "/dev/mmcblk0p6"
#define FROM_ROOTFS OS_DIR "/from-rootfs"   /* mkfs time and size of the last image copied from it */
#define OURS       "/usr/libexec/rm10/os-slot"
#define UPDATE_IMG "/userdata/update.img"   /* the file U-Boot stored for the vendor's recovery */
#define BOOT_DEV   "/dev/mmcblk0p3"
#define BOOT_MAX   (32u << 20)                /* the boot partition */
#define BUNDLED    "/lower/usr/share/rm10/boot.img"
#define BRIDGE     OS_DIR "/boot-bridge"      /* "tried=0" or "tried=1" */
#define BRIDGE_HDR OS_DIR "/boot-bridge.hdr"  /* FIT header of the boot image on trial */
#define BRIDGE_PREV OS_DIR "/boot-bridge.prev" /* the boot partition before it */
#define FAILED_HDR OS_DIR "/boot-failed.hdr"  /* FIT header of a boot image that did not start */
#define HDR_MAX    65536

static void say(const char *fmt, ...)
{
	char buf[256];
	va_list ap;
	va_start(ap, fmt);
	int n = vsnprintf(buf, sizeof(buf), fmt, ap);
	va_end(ap);
	int fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
	if (fd >= 0) {
		if (n > 0 && write(fd, buf, strlen(buf)) < 0) { /* nothing else to report to */ }
		close(fd);
	}
}

static void fail(const char *what)
{
	say("<3>init: %s failed: %s; rebooting in 10 s\n", what, strerror(errno));
	sleep(10);
	sync();
	reboot(RB_AUTOBOOT);
	for (;;)
		pause();
}

static int loop_attach(const char *file);

#ifdef SLOTS
struct state {
	char active, trial, failed;
	int tried;
};

static char slot_of(const char *text, const char *key)
{
	const char *p = strstr(text, key);

	if (!p || (p != text && p[-1] != '\n'))
		return 0;
	p += strlen(key);
	return (*p == 'a' || *p == 'b') ? *p : 0;
}

static void state_read(struct state *st)
{
	char text[256] = "";
	int fd = open(STATE, O_RDONLY | O_CLOEXEC);

	memset(st, 0, sizeof(*st));
	if (fd >= 0) {
		ssize_t n = read(fd, text, sizeof(text) - 1);
		text[n > 0 ? n : 0] = '\0';
		close(fd);
	}
	st->active = slot_of(text, "active=");
	st->trial = slot_of(text, "trial=");
	st->failed = slot_of(text, "failed=");
	st->tried = strstr(text, "tried=1") != NULL;
	if (!st->active)
		st->active = 'a';
}

/* Written to a new file, then renamed over the old one, so a power cut leaves one or the other. A write
 * that fails leaves the old file as it was. 0, or -1 when nothing was written. */
static int state_write(const struct state *st)
{
	char text[128];
	int n = snprintf(text, sizeof(text), "active=%c\n", st->active);
	int fd;

	if (st->trial)
		n += snprintf(text + n, sizeof(text) - n, "trial=%c\ntried=%d\n", st->trial, st->tried);
	if (st->failed)
		n += snprintf(text + n, sizeof(text) - n, "failed=%c\n", st->failed);
	fd = open(STATE ".new", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd < 0) {
		say("<3>init: cannot write %s: %s\n", STATE, strerror(errno));
		return -1;
	}
	if (write(fd, text, (size_t)n) != n || fsync(fd)) {
		say("<3>init: cannot write %s: %s\n", STATE, strerror(errno));
		close(fd);
		unlink(STATE ".new");
		return -1;
	}
	close(fd);
	if (rename(STATE ".new", STATE)) {
		say("<3>init: cannot write %s: %s\n", STATE, strerror(errno));
		unlink(STATE ".new");
		return -1;
	}
	fd = open(OS_DIR, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (fd >= 0) {
		fsync(fd);
		close(fd);
	}
	return 0;
}

static int lower_mount(const char *image, int quiet);

/* ---- boot partition ---- */

static unsigned char copybuf[1 << 16];

static int fsync_dir(const char *dir)
{
	int fd = open(dir, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	int r = fd < 0 ? -1 : fsync(fd);
	if (fd >= 0)
		close(fd);
	return r;
}

/* The FIT header (the device tree blob at the start: names, sizes and the SHA-256 of every part) of a boot
 * image, a boot partition or a saved header file. Its length, or -1. */
static long fit_hdr(const char *path, unsigned char *buf)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	uint32_t len;
	long n;

	if (fd < 0)
		return -1;
	if (read(fd, buf, 8) != 8 || buf[0] != 0xd0 || buf[1] != 0x0d || buf[2] != 0xfe || buf[3] != 0xed) {
		close(fd);
		return -1;
	}
	len = (uint32_t)buf[4] << 24 | (uint32_t)buf[5] << 16 | (uint32_t)buf[6] << 8 | buf[7];
	if (len < 40 || len > HDR_MAX || lseek(fd, 0, SEEK_SET)) {
		close(fd);
		return -1;
	}
	n = read(fd, buf, len);
	close(fd);
	return n == (long)len ? n : -1;
}

/* 1 when both carry the same FIT header, 0 otherwise (also when either cannot be read). */
static int same_boot(const char *a, const char *b)
{
	static unsigned char ha[HDR_MAX], hb[HDR_MAX];
	long la = fit_hdr(a, ha), lb = fit_hdr(b, hb);

	return la > 0 && la == lb && !memcmp(ha, hb, (size_t)la);
}

static uint32_t be32(const unsigned char *p)
{
	return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}

/* Where the FIT's data ends: past the header, each image's data-position (or data-offset, counted from the
 * end of the header) plus its data-size. -1 if the header does not read as a device tree. */
static long fit_end(const unsigned char *h, long len)
{
	uint32_t off_struct = be32(h + 8), off_strings = be32(h + 12), size_struct = be32(h + 36);
	long end = len, base = (len + 3) & ~3L;
	long pos[16], off[16], size[16];
	int depth = -1;
	uint32_t at = off_struct;

	if (off_struct >= (uint32_t)len || off_strings >= (uint32_t)len || size_struct > (uint32_t)len - off_struct)
		return -1;
	while (at + 4 <= off_struct + size_struct) {
		uint32_t token = be32(h + at);
		at += 4;
		if (token == 1) {                       /* FDT_BEGIN_NODE: name, NUL, padding */
			while (at < (uint32_t)len && h[at])
				at++;
			at = (at + 4) & ~3u;
			if (++depth >= 16)
				return -1;
			pos[depth] = off[depth] = size[depth] = -1;
		} else if (token == 2) {                /* FDT_END_NODE */
			if (depth < 0)
				return -1;
			if (size[depth] >= 0 && (pos[depth] >= 0 || off[depth] >= 0)) {
				long e = (pos[depth] >= 0 ? pos[depth] : base + off[depth]) + size[depth];
				if (e > end)
					end = e;
			}
			depth--;
		} else if (token == 3) {                /* FDT_PROP: len, nameoff, value */
			if (at + 8 > (uint32_t)len || depth < 0)
				return -1;
			uint32_t plen = be32(h + at), name = be32(h + at + 4);
			const char *pname = (const char *)h + off_strings + name;
			at += 8;
			if (off_strings + name >= (uint32_t)len || plen > (uint32_t)len - at)
				return -1;
			if (plen == 4 && !strcmp(pname, "data-position"))
				pos[depth] = be32(h + at);
			else if (plen == 4 && !strcmp(pname, "data-offset"))
				off[depth] = be32(h + at);
			else if (plen == 4 && !strcmp(pname, "data-size"))
				size[depth] = be32(h + at);
			at = (at + plen + 3) & ~3u;
		} else if (token == 4) {                /* FDT_NOP */
			continue;
		} else if (token == 9) {                /* FDT_END */
			return end;
		} else {
			return -1;
		}
	}
	return -1;
}

/* A whole boot image: a FIT header whose data fits the partition and, for a file, a size that covers all of
 * that data (a copy cut short by a power cut does not pass). Its size (for the partition itself, where
 * stat gives no size, the end of its data), or -1. */
static long boot_size(const char *path)
{
	static unsigned char h[HDR_MAX];
	struct stat st;
	long hl = fit_hdr(path, h), end;

	if (hl < 0 || stat(path, &st))
		return -1;
	end = fit_end(h, hl);
	if (end < 0 || end > (long)BOOT_MAX)
		return -1;
	if (S_ISBLK(st.st_mode))
		return end;
	if (st.st_size < end || st.st_size > (off_t)BOOT_MAX)
		return -1;
	return (long)st.st_size;
}

/* Writes a boot image to the boot partition and reads it back past the cache. 0 when it reads back. */
static int boot_write(const char *src)
{
	static unsigned char back[1 << 16];
	long size = boot_size(src), left;
	int in, out;

	if (size < 0)
		return -1;
	in = open(src, O_RDONLY | O_CLOEXEC);
	out = open(BOOT_DEV, O_WRONLY | O_CLOEXEC);
	if (in < 0 || out < 0)
		goto fail;
	for (left = size; left; ) {
		ssize_t n = read(in, copybuf, left < (long)sizeof(copybuf) ? (size_t)left : sizeof(copybuf));
		if (n <= 0 || write(out, copybuf, (size_t)n) != n)
			goto fail;
		left -= n;
	}
	if (fsync(out) || ioctl(out, BLKFLSBUF, 0))
		goto fail;
	close(out);
	out = open(BOOT_DEV, O_RDONLY | O_CLOEXEC);
	if (out < 0 || ioctl(out, BLKFLSBUF, 0) || lseek(in, 0, SEEK_SET))
		goto fail;
	for (left = size; left; ) {
		size_t want = left < (long)sizeof(copybuf) ? (size_t)left : sizeof(copybuf);
		if (read(in, copybuf, want) != (ssize_t)want || read(out, back, want) != (ssize_t)want)
			goto fail;
		if (memcmp(copybuf, back, want)) {
			errno = EIO;
			goto fail;
		}
		left -= (long)want;
	}
	close(in);
	close(out);
	return 0;
fail:
	say("<2>init: writing %s to the boot partition failed: %s\n", src, strerror(errno));
	if (in >= 0)
		close(in);
	if (out >= 0)
		close(out);
	return -1;
}

/* Saves the whole boot partition to a file (written beside, then renamed). 0 on success. */
static int boot_save(const char *dst)
{
	char tmp[96];
	unsigned left;
	int in, out;

	snprintf(tmp, sizeof(tmp), "%s.new", dst);
	if (boot_size(BOOT_DEV) < 0) {
		say("<4>init: the boot partition holds no whole boot image; not saving it\n");
		return 1;
	}
	in = open(BOOT_DEV, O_RDONLY | O_CLOEXEC);
	out = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0600);
	if (in < 0 || out < 0)
		goto fail;
	for (left = BOOT_MAX; left; ) {
		ssize_t n = read(in, copybuf, left < sizeof(copybuf) ? left : sizeof(copybuf));
		if (n <= 0 || write(out, copybuf, (size_t)n) != n)
			goto fail;
		left -= (unsigned)n;
	}
	if (fsync(out))
		goto fail;
	close(in);
	close(out);
	if (rename(tmp, dst))
		goto fail_unlink;
	fsync_dir(OS_DIR);
	return 0;
fail:
	if (in >= 0)
		close(in);
	if (out >= 0)
		close(out);
fail_unlink:
	say("<3>init: saving the boot partition to %s failed: %s\n", dst, strerror(errno));
	unlink(tmp);
	return -1;
}

static void restart(void)
{
	sync();
	reboot(RB_AUTOBOOT);
	for (;;)
		pause();
}

/* Makes the boot partition hold the boot image of the slot mounted on /lower (see the top). 0 when it
 * already does or the slot has none; -1 when it cannot (the boot partition is untouched); -2 when writing
 * failed (the boot partition may be torn). On success it restarts and does not return. */
static int boot_sync(char slot)
{
	char saved[64], other_saved[64];
	const char *src;
	char other = slot == 'a' ? 'b' : 'a';

	snprintf(saved, sizeof(saved), OS_DIR "/boot-%c.img", slot);
	snprintf(other_saved, sizeof(other_saved), OS_DIR "/boot-%c.img", other);
	src = !access(BUNDLED, R_OK) ? BUNDLED : !access(saved, R_OK) ? saved : NULL;
	if (!src || same_boot(BOOT_DEV, src))
		return 0;
	if (same_boot(src, FAILED_HDR)) {
		say("<3>init: the boot image of image %c did not start before; not writing it\n", slot);
		return -1;
	}
	if (boot_size(src) < 0) {
		say("<3>init: %s is not a boot image\n", src);
		return -1;
	}
	/* What the boot partition holds now belongs to the slot this start comes from: kept for it, unless it
	 * has a copy already (an install into a slot removes its copy). */
	if (access(other_saved, F_OK) && boot_save(other_saved) < 0)
		return -1;
	say("<5>init: writing the boot image of image %c to the boot partition\n", slot);
	if (boot_write(src) && boot_write(src)) {
		/* Torn: put back what it held, so the next start gets past U-Boot. */
		if (boot_size(other_saved) >= 0 && (!boot_write(other_saved) || !boot_write(other_saved))) {
			say("<3>init: the previous boot image is back\n");
			return -1;
		}
		say("<2>init: the boot partition may be torn and could not be put back\n");
		return -2;
	}
	say("<5>init: boot partition written; restarting into it\n");
	restart();
	return 0;
}

static int text_write(const char *path, const char *text)
{
	char tmp[96];
	int fd, n = (int)strlen(text);

	snprintf(tmp, sizeof(tmp), "%s.new", path);
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd < 0)
		return -1;
	if (write(fd, text, (size_t)n) != n || fsync(fd)) {
		close(fd);
		unlink(tmp);
		return -1;
	}
	close(fd);
	if (rename(tmp, path)) {
		unlink(tmp);
		return -1;
	}
	return fsync_dir(OS_DIR);
}

/* The bridge's kernel trial (see the top). Acts only while the boot partition holds the image on trial:
 * a marker left from before a reflash is dropped. */
static void boot_bridge_check(void)
{
	char text[32] = "";
	int fd;

	if (access(BRIDGE, F_OK))
		return;
	if (!same_boot(BOOT_DEV, BRIDGE_HDR)) {
		say("<4>init: dropping a kernel trial that the boot partition no longer holds\n");
		unlink(BRIDGE);
		unlink(BRIDGE_HDR);
		unlink(BRIDGE_PREV);
		fsync_dir(OS_DIR);
		return;
	}
	fd = open(BRIDGE, O_RDONLY | O_CLOEXEC);
	if (fd >= 0) {
		ssize_t n = read(fd, text, sizeof(text) - 1);
		text[n > 0 ? n : 0] = '\0';
		close(fd);
	}
	if (!strstr(text, "tried=1")) {
		if (text_write(BRIDGE, "tried=1\n"))
			say("<3>init: cannot mark the kernel trial: %s\n", strerror(errno));
		else
			say("<5>init: trying the new boot image once\n");
		return;
	}
	say("<4>init: the new boot image was not confirmed; putting the previous one back\n");
	if (boot_size(BRIDGE_PREV) < 0 || (boot_write(BRIDGE_PREV) && boot_write(BRIDGE_PREV))) {
		/* The trial ends here either way: kept, it would restart the device again and again. The saved
		 * copy stays for a repair by hand. */
		say("<2>init: cannot put the previous boot image back; keeping the new one\n");
		unlink(BRIDGE);
		unlink(BRIDGE_HDR);
		fsync_dir(OS_DIR);
		return;
	}
	rename(BRIDGE_HDR, FAILED_HDR);
	unlink(BRIDGE);
	unlink(BRIDGE_PREV);
	fsync_dir(OS_DIR);
	restart();
}

/* Copies an image of ours found in the rootfs partition into a slot, once (see the top). */
static void install_from_rootfs(void)
{
	unsigned char sb[96];
	char id[48], seen[48] = "", dst[64], tmp[72], buf[1 << 16];
	unsigned long long used, left;
	unsigned mkfs;
	struct state st;
	int in, out, ours, mounted, fd;

	in = open(ROOTFS_DEV, O_RDONLY | O_CLOEXEC);
	if (in < 0)
		return;
	if (read(in, sb, sizeof(sb)) != (ssize_t)sizeof(sb) || memcmp(sb, "hsqs", 4)) {
		close(in);
		return;
	}
	memcpy(&mkfs, sb + 8, 4);
	memcpy(&used, sb + 40, 8);
	snprintf(id, sizeof(id), "%u-%llu", mkfs, used);
	fd = open(FROM_ROOTFS, O_RDONLY | O_CLOEXEC);
	if (fd >= 0) {
		ssize_t n = read(fd, seen, sizeof(seen) - 1);
		seen[n > 0 ? n : 0] = '\0';
		close(fd);
		seen[strcspn(seen, "\n")] = '\0';
	}
	if (!strcmp(id, seen)) {
		close(in);
		return;
	}
	/* Ours only: it must mount and carry os-slot. The vendor's rootfs is noted, not checked again; one that
	 * did not mount is not noted, so a passing loop or mount failure is tried again at the next boot. */
	mounted = !lower_mount(ROOTFS_DEV, 1);
	ours = mounted && !access("/lower" OURS, X_OK);
	if (mounted)
		umount("/lower");
	mkdir("/userdata/system", 0755);
	mkdir(OS_DIR, 0755);
	if (!ours) {
		if (!mounted) {
			close(in);
			return;
		}
		fd = open(FROM_ROOTFS, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
		if (fd >= 0) {
			if (write(fd, id, strlen(id)) < 0 || fsync(fd)) { /* checked again next boot, harmless */ }
			close(fd);
		}
		close(in);
		return;
	}
	state_read(&st);
	if (access(STATE, F_OK))
		st.active = 'b';            /* first install: the copy goes to a */
	st.active = st.active == 'a' ? 'b' : 'a';
	snprintf(dst, sizeof(dst), OS_DIR "/%c.squashfs", st.active);
	snprintf(tmp, sizeof(tmp), "%s.new", dst);
	/* The file U-Boot stored for the vendor's recovery is not needed once we booted, and it can take the
	 * room the copy needs: removed first, so a full /userdata does not stop the install (the rootfs
	 * partition still holds the image, so a failed copy is tried again at the next boot). */
	if (!unlink(UPDATE_IMG))
		sync();
	say("<5>init: installing the image from the rootfs partition into image %c\n", st.active);
	out = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (out < 0 || lseek(in, 0, SEEK_SET)) {
		say("<3>init: cannot write %s: %s\n", tmp, strerror(errno));
		goto done;
	}
	for (left = (used + 4095) & ~4095ULL; left; ) {
		ssize_t n = read(in, buf, left < sizeof(buf) ? left : sizeof(buf));
		if (n <= 0 || write(out, buf, (size_t)n) != n) {
			say("<3>init: copying the rootfs partition failed: %s\n", strerror(errno));
			unlink(tmp);
			goto done;
		}
		left -= (unsigned long long)n;
	}
	if (fsync(out) || rename(tmp, dst)) {
		say("<3>init: cannot write %s: %s\n", dst, strerror(errno));
		goto done;
	}
	snprintf(tmp, sizeof(tmp), OS_DIR "/boot-%c.img", st.active);
	unlink(tmp);                /* the old image's kernel copy: this one carries its own */
	st.trial = 0;
	st.tried = 0;
	st.failed = 0;
	if (state_write(&st))
		goto done;              /* not noted as copied: the next boot copies it again */
	fd = open(FROM_ROOTFS, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd >= 0) {
		if (write(fd, id, strlen(id)) < 0 || fsync(fd)) { /* copied again on the next boot, harmless */ }
		close(fd);
	}
	sync();
done:
	if (out >= 0)
		close(out);
	close(in);
}

static char other_of(char slot)
{
	return slot == 'a' ? 'b' : 'a';
}

static void slot_image(char slot, char *image, size_t len)
{
	snprintf(image, len, OS_DIR "/%c.squashfs", slot);
}

/* Mounts a slot's image on /lower and, unless do_sync is 0, makes the boot partition match it. 0 when booted
 * from it, -1 when it did not mount or (must_sync) its boot image cannot be written (nothing stays mounted). */
static int slot_mount(char slot, int do_sync, int must_sync)
{
	char image[64];
	int r;

	slot_image(slot, image, sizeof(image));
	if (lower_mount(image, 0))
		return -1;
	r = do_sync ? boot_sync(slot) : 0;
	if (r && must_sync) {
		umount("/lower");
		return -1;
	}
	return 0;
}

static int rootfs_partition(void);

/* Mounts the system to boot (see the top). A trial gets one boot, counted only once the boot partition
 * holds its kernel: the restart that writes it does not use up the trial. */
static void slot_boot(void)
{
	struct state st;

	int do_sync = 1;

	state_read(&st);
	if (st.trial && st.trial != st.active) {
		if (!st.tried) {
			if (!slot_mount(st.trial, 1, 1)) {
				st.tried = 1;
				if (!state_write(&st)) {
					say("<5>init: trying image %c once; image %c stays active\n", st.trial, st.active);
					return;
				}
				/* Unsaved, the trial would boot again at every start and never fall back. The state cannot
				 * be written: the active image boots on the kernel there now, without writing the boot
				 * partition back, or each start would write one and then the other. */
				say("<3>init: cannot record the trial of image %c; booting image %c\n", st.trial, st.active);
				umount("/lower");
				do_sync = 0;
			} else {
				say("<4>init: image %c cannot boot; back to image %c\n", st.trial, st.active);
				st.failed = st.trial;
				st.trial = 0;
				st.tried = 0;
				state_write(&st);
			}
		} else {
			say("<4>init: image %c was not confirmed; back to image %c\n", st.trial, st.active);
			st.failed = st.trial;
			st.trial = 0;
			st.tried = 0;
			state_write(&st);
		}
	}
	if (!slot_mount(st.active, do_sync, 0) || !slot_mount(other_of(st.active), do_sync, 0))
		return;
	if (lower_mount(IMAGE, 0) && rootfs_partition())
		fail("mount a system image");
}
#endif

#ifdef SLOTS
/* Last way to boot, when no slot holds a system (the first copy failed): our image straight from the
 * rootfs partition, read-only. 0 when mounted on /lower; the vendor's system there is never booted. */
static int rootfs_partition(void)
{
	if (lower_mount(ROOTFS_DEV, 0))
		return -1;
	if (access("/lower" OURS, X_OK)) {
		umount("/lower");
		return -1;
	}
	say("<4>init: no slot holds a system; booting the image in the rootfs partition\n");
	return 0;
}
#endif

/* Attaches and mounts an image on /lower; -1 if it is missing or does not mount. */
static int lower_mount(const char *image, int quiet)
{
	struct loop_info64 li;
	char lname[32];
	int lfd = loop_attach(image);

	if (lfd < 0)
		return -1;
	if (ioctl(lfd, LOOP_GET_STATUS64, &li)) {
		ioctl(lfd, LOOP_CLR_FD, 0);
		close(lfd);
		return -1;
	}
	snprintf(lname, sizeof(lname), "/dev/loop%u", li.lo_number);
	if (mount(lname, "/lower", "squashfs", MS_RDONLY, NULL)) {
		if (!quiet)
			say("<3>init: %s does not mount: %s\n", image, strerror(errno));
		ioctl(lfd, LOOP_CLR_FD, 0);
		close(lfd);
		return -1;
	}
	close(lfd);
	if (!quiet)
		say("<6>init: system image %s\n", image);
	return 0;
}

static int loop_attach(const char *file)
{
	int ctl = open("/dev/loop-control", O_RDWR | O_CLOEXEC);
	if (ctl < 0)
		return -1;
	int n = ioctl(ctl, LOOP_CTL_GET_FREE);
	close(ctl);
	if (n < 0)
		return -1;
	char dev[32];
	snprintf(dev, sizeof(dev), "/dev/loop%d", n);
	int ffd = open(file, O_RDONLY | O_CLOEXEC);
	if (ffd < 0)
		return -1;
	int lfd = open(dev, O_RDONLY | O_CLOEXEC);
	if (lfd < 0) {
		close(ffd);
		return -1;
	}
	struct loop_config cfg;
	memset(&cfg, 0, sizeof(cfg));
	cfg.fd = (unsigned)ffd;
	cfg.info.lo_flags = LO_FLAGS_READ_ONLY | LO_FLAGS_AUTOCLEAR;
	strncpy((char *)cfg.info.lo_file_name, file, LO_NAME_SIZE - 1);
	if (ioctl(lfd, LOOP_CONFIGURE, &cfg) < 0) {
		close(ffd);
		close(lfd);
		return -1;
	}
	close(ffd);
	return lfd; /* kept open until the squashfs is mounted */
}

int main(void)
{
	mkdir("/dev", 0755);
	mkdir("/proc", 0755);
	mkdir("/sys", 0755);
	if (mount("devtmpfs", "/dev", "devtmpfs", 0, NULL) && errno != EBUSY)
		fail("mount /dev");
	if (mount("proc", "/proc", "proc", 0, NULL))
		fail("mount /proc");
	if (mount("sysfs", "/sys", "sysfs", 0, NULL))
		fail("mount /sys");

	struct stat st;
	for (int i = 0; i < 100 && stat(DATA_DEV, &st); i++)
		usleep(100 * 1000);
	mkdir("/userdata", 0755);
	if (mount(DATA_DEV, "/userdata", "ext4", MS_NOATIME, NULL))
		fail("mount " DATA_DEV);

	mkdir("/lower", 0755);
#ifdef SLOTS
	install_from_rootfs();
	boot_bridge_check();
	slot_boot();
#else
	if (lower_mount(IMAGE, 0))
		fail("mount " IMAGE);
#endif

	mkdir("/rw", 0755);
	if (mount("tmpfs", "/rw", "tmpfs", 0, "mode=0755"))
		fail("mount tmpfs");
	mkdir("/rw/upper", 0755);
	mkdir("/rw/work", 0755);
	mkdir("/newroot", 0755);
	if (mount("overlay", "/newroot", "overlay", 0,
		  "lowerdir=/lower,upperdir=/rw/upper,workdir=/rw/work"))
		fail("mount overlay");

	mkdir("/newroot/userdata", 0755);
	if (mount("/userdata", "/newroot/userdata", NULL, MS_MOVE, NULL))
		fail("move /userdata");
	const char *keep[] = { "/dev", "/proc", "/sys" };
	for (unsigned i = 0; i < sizeof(keep) / sizeof(keep[0]); i++) {
		char to[32];
		snprintf(to, sizeof(to), "/newroot%s", keep[i]);
		if (mount(keep[i], to, NULL, MS_MOVE, NULL))
			fail("move mount");
	}

	/* The initramfs is not freed: it holds a few kilobytes and this boot path is for development. */
	if (chdir("/newroot") || mount(".", "/", NULL, MS_MOVE, NULL) || chroot(".") || chdir("/"))
		fail("switch root");
	execl("/sbin/init", "/sbin/init", (char *)NULL);
	fail("exec /sbin/init");
	return 1;
}
