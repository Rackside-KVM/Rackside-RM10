/*
 * Development boot /init. Mounts the system image from a file on the userdata partition:
 *
 *   /dev/mmcblk0p8 (ext4)  ->  /system/rootfs.squashfs (read-only, loop)
 *   + tmpfs upper layer    ->  overlay, which becomes /
 *
 * The upper layer is in RAM, so every boot starts from the image. The userdata partition stays
 * mounted at /userdata for what must persist. On any failure it logs to the kernel log and
 * reboots; a plain reboot boots the eMMC system again.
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
	int lfd = open(dev, O_RDONLY | O_CLOEXEC);
	if (ffd < 0 || lfd < 0)
		return -1;
	struct loop_config cfg;
	memset(&cfg, 0, sizeof(cfg));
	cfg.fd = (unsigned)ffd;
	cfg.info.lo_flags = LO_FLAGS_READ_ONLY | LO_FLAGS_AUTOCLEAR;
	strncpy((char *)cfg.info.lo_file_name, file, LO_NAME_SIZE - 1);
	if (ioctl(lfd, LOOP_CONFIGURE, &cfg) < 0)
		return -1;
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
	say("<6>init: development boot, image %s\n", IMAGE);

	struct stat st;
	for (int i = 0; i < 100 && stat(DATA_DEV, &st); i++)
		usleep(100 * 1000);
	mkdir("/userdata", 0755);
	if (mount(DATA_DEV, "/userdata", "ext4", MS_NOATIME, NULL))
		fail("mount " DATA_DEV);

	int lfd = loop_attach(IMAGE);
	if (lfd < 0)
		fail("loop " IMAGE);
	char lname[32];
	struct loop_info64 li;
	if (ioctl(lfd, LOOP_GET_STATUS64, &li))
		fail("loop status");
	snprintf(lname, sizeof(lname), "/dev/loop%u", li.lo_number);
	mkdir("/lower", 0755);
	if (mount(lname, "/lower", "squashfs", MS_RDONLY, NULL))
		fail("mount squashfs");
	close(lfd);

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
