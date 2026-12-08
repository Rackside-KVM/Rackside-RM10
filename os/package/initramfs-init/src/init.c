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

/* The slot to boot now; a trial gets one boot. */
static char slot_pick(void)
{
	struct state st;

	state_read(&st);
	if (!st.trial || st.trial == st.active)
		return st.active;
	if (!st.tried) {
		st.tried = 1;
		/* Unsaved, the trial would boot again at every start and never fall back: boot the active one. */
		if (state_write(&st)) {
			say("<3>init: cannot record the trial of image %c; booting image %c\n", st.trial, st.active);
			return st.active;
		}
		say("<5>init: trying image %c once; image %c stays active\n", st.trial, st.active);
		return st.trial;
	}
	say("<4>init: image %c was not confirmed; back to image %c\n", st.trial, st.active);
	st.failed = st.trial;
	st.trial = 0;
	st.tried = 0;
	state_write(&st);
	return st.active;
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
	char slot = slot_pick();
	char image[64];
	snprintf(image, sizeof(image), OS_DIR "/%c.squashfs", slot);
	if (lower_mount(image, 0)) {
		snprintf(image, sizeof(image), OS_DIR "/%c.squashfs", slot == 'a' ? 'b' : 'a');
		if (lower_mount(image, 0) && lower_mount(IMAGE, 0) && rootfs_partition())
			fail("mount a system image");
	}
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
