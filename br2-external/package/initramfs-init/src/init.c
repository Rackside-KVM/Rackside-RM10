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

/* Written to a new file, then renamed over the old one, so a power cut leaves one or the other. */
static void state_write(const struct state *st)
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
		return;
	}
	if (write(fd, text, (size_t)n) != n || fsync(fd))
		say("<3>init: cannot write %s: %s\n", STATE, strerror(errno));
	close(fd);
	if (rename(STATE ".new", STATE))
		say("<3>init: cannot write %s: %s\n", STATE, strerror(errno));
	fd = open(OS_DIR, O_RDONLY | O_DIRECTORY | O_CLOEXEC);
	if (fd >= 0) {
		fsync(fd);
		close(fd);
	}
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
		state_write(&st);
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

/* Attaches and mounts an image on /lower; -1 if it is missing or does not mount. */
static int lower_mount(const char *image)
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
		say("<3>init: %s does not mount: %s\n", image, strerror(errno));
		ioctl(lfd, LOOP_CLR_FD, 0);
		close(lfd);
		return -1;
	}
	close(lfd);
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
	char slot = slot_pick();
	char image[64];
	snprintf(image, sizeof(image), OS_DIR "/%c.squashfs", slot);
	if (lower_mount(image)) {
		snprintf(image, sizeof(image), OS_DIR "/%c.squashfs", slot == 'a' ? 'b' : 'a');
		if (lower_mount(image) && lower_mount(IMAGE))
			fail("mount a system image");
	}
#else
	if (lower_mount(IMAGE))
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
