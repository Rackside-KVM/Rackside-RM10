"""Static checks of the hardening that needs the device to prove: unit limits, device node access, groups,
sysctls and kernel options. They read the files that go into the image; what the device does with them is
in docs/dev/device-tests.md ("Hardening")."""

import os
import re
import unittest

HERE = os.path.dirname(__file__)
ROOT = os.path.join(HERE, "..", "..", "..")
OVERLAY = os.path.join(ROOT, "os", "board", "rm10", "rootfs-overlay")
SYSTEMD = os.path.join(OVERLAY, "usr", "lib", "systemd", "system")
GROUP = "kvmd-media-read"

# Options that set up a namespace: the kernel has CONFIG_NAMESPACES off (no user, net, pid, uts, ipc
# namespaces), and a unit asking for them fails to start (226/NAMESPACE).
NAMESPACE_OPTIONS = (
    "PrivateNetwork", "PrivateUsers", "PrivatePIDs", "PrivateIPC", "ProtectHostname", "ProtectClock",
    "ProtectProc", "JoinsNamespaceOf", "NetworkNamespacePath", "IPCNamespacePath", "DynamicUser",
)
# Mount options (a mount namespace) are not used by these drop-ins either: the rootfs is read-only already.
MOUNT_OPTIONS = (
    "PrivateTmp", "PrivateDevices", "ProtectSystem", "ProtectHome", "ReadWritePaths", "ReadOnlyPaths",
    "InaccessiblePaths", "ProtectKernelTunables", "ProtectKernelLogs", "ProtectControlGroups",
)

# unit -> (drop-in, the exact capability set)
DROP_INS = {
    "kvmd-nginx": ("kvmd-nginx.service.d/10-sandbox.conf",
                   {"CAP_NET_BIND_SERVICE", "CAP_SETUID", "CAP_SETGID", "CAP_CHOWN", "CAP_DAC_OVERRIDE", "CAP_KILL"}),
    "kvmd-janus": ("kvmd-janus.service.d/10-sandbox.conf", {"CAP_NET_RAW"}),
    "kvmd-media": ("kvmd-media.service.d/10-sandbox.conf", set()),
    "lt86102d": ("lt86102d.service.d/10-sandbox.conf", {"CAP_NET_ADMIN"}),
    "wpa_supplicant@": ("wpa_supplicant@.service.d/20-sandbox.conf", {"CAP_NET_ADMIN", "CAP_NET_RAW", "CAP_CHOWN"}),
    "rm10-ap": ("rm10-ap.service.d/10-sandbox.conf", {"CAP_NET_ADMIN", "CAP_NET_RAW", "CAP_CHOWN"}),
}
# Units that run sudo (setuid): NoNewPrivileges would stop it.
SUDO_UNITS = ("rm10-extras.service", "rm10-screen.service")


def read(*parts: str) -> str:
    with open(os.path.join(*parts), encoding="utf-8") as f:
        return f.read()


def directives(text: str) -> list:
    return [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]


def options(path: str) -> dict:
    out: dict = {}
    for line in directives(read(SYSTEMD, path)):
        if "=" in line:
            key, value = line.split("=", 1)
            out[key] = value
    return out


def users_table(path: str) -> dict:
    """username (or the group made alone) -> list of groups, from a package's *_USERS table."""
    table: dict = {}
    text = read(ROOT, path)
    block = re.search(r"define \w+_USERS\n(.*?)\nendef", text, re.S)
    assert block, path
    for line in block.group(1).splitlines():
        fields = line.split()
        if len(fields) < 8 or line.lstrip().startswith("#"):
            continue
        name, group, groups = fields[0], fields[2], fields[7]
        table[name if name != "-" else "group:" + group] = groups.split(",") if groups != "-" else []
    return table


class SandboxTest(unittest.TestCase):
    def test_each_unit_has_its_drop_in_with_its_own_capabilities(self) -> None:
        for unit, (path, caps) in DROP_INS.items():
            with self.subTest(unit=unit):
                opts = options(path)
                self.assertEqual(opts.get("NoNewPrivileges"), "yes")
                self.assertEqual(set(opts.get("CapabilityBoundingSet", "").split()), caps)
                self.assertEqual(opts.get("SystemCallArchitectures"), "native")
                for key in ("LockPersonality", "RestrictRealtime", "RestrictSUIDSGID"):
                    self.assertEqual(opts.get(key), "yes", key)
                self.assertTrue(opts.get("RestrictAddressFamilies", "").startswith("AF_"))

    def test_no_option_that_needs_a_namespace(self) -> None:
        for unit, (path, _caps) in DROP_INS.items():
            with self.subTest(unit=unit):
                for key in options(path):
                    self.assertNotIn(key, NAMESPACE_OPTIONS + MOUNT_OPTIONS)

    def test_nothing_that_uses_sudo_gets_no_new_privileges(self) -> None:
        for name in SUDO_UNITS + ("kvmd.service",):
            self.assertFalse(os.path.exists(os.path.join(SYSTEMD, name + ".d")), name)
        for name in SUDO_UNITS:
            path = os.path.join(SYSTEMD, name)
            if os.path.exists(path):
                self.assertNotIn("NoNewPrivileges", read(path))
        # The units with a drop-in do not run sudo themselves (the ones whose file is in the image).
        for unit in DROP_INS:
            path = os.path.join(SYSTEMD, unit + ".service")
            if os.path.exists(path):
                self.assertNotIn("sudo", read(path))
        for helper in ("ap-iface",):
            self.assertNotIn("sudo", read(OVERLAY, "usr", "libexec", "rm10", helper))

    def test_janus_has_no_system_call_filter(self) -> None:
        # Left out until it has been tried on the device (plugins, libnice).
        self.assertNotIn("SystemCallFilter", options(DROP_INS["kvmd-janus"][0]))

    def test_the_web_server_keeps_what_the_master_needs(self) -> None:
        # The root master binds 80 and 443, switches to the worker user, and signals its workers.
        caps = DROP_INS["kvmd-nginx"][1]
        self.assertTrue({"CAP_NET_BIND_SERVICE", "CAP_SETUID", "CAP_SETGID", "CAP_KILL"} <= caps)
        self.assertEqual(options(DROP_INS["kvmd-nginx"][0]).get("SystemCallFilter"), "@system-service")


class DeviceNodesTest(unittest.TestCase):
    def rules(self) -> list:
        return directives(read(OVERLAY, "usr", "lib", "udev", "rules.d", "99-kvmd.rules"))

    def rule(self, kernel: str) -> str:
        found = [r for r in self.rules() if r.startswith('KERNEL=="' + kernel)]
        self.assertEqual(len(found), 1, kernel)
        return found[0]

    def test_only_kvmd_opens_the_hid_gadget_and_the_capture_node(self) -> None:
        for kernel in ("hidg0", "hidg1", "hidg2", "video[0-9]*"):
            with self.subTest(node=kernel):
                rule = self.rule(kernel)
                self.assertIn('OWNER="kvmd"', rule)
                self.assertIn('MODE="0600"', rule)

    def test_the_subdevice_is_for_the_group_that_reads_the_video(self) -> None:
        rule = self.rule("v4l-subdev")
        self.assertIn('GROUP="%s"' % GROUP, rule)
        self.assertIn('MODE="0660"', rule)

    def test_the_group_has_the_readers_and_not_the_web_server(self) -> None:
        kvmd = users_table("os/package/kvmd/kvmd.mk")
        screen = users_table("os/package/rm10-screen/rm10-screen.mk")
        self.assertIn("group:" + GROUP, kvmd)
        for user in ("kvmd", "kvmd-janus", "kvmd-media", "kvmd-vnc"):
            self.assertIn(GROUP, kvmd[user], user)
        self.assertIn(GROUP, screen["rm10-screen"])
        # The web server reaches kvmd's sockets through the group kvmd, and must not reach the video.
        self.assertIn("kvmd", kvmd["kvmd-nginx"])
        self.assertNotIn(GROUP, kvmd["kvmd-nginx"])
        for name, groups in list(kvmd.items()) + list(screen.items()):
            if name not in ("kvmd", "kvmd-janus", "kvmd-media", "kvmd-vnc", "rm10-screen"):
                self.assertNotIn(GROUP, groups, name)

    def test_the_sinks_are_made_in_that_group(self) -> None:
        yaml = read(OVERLAY, "usr", "lib", "kvmd", "main.yaml")
        self.assertIn('"--sink-group=%s"' % GROUP, yaml)
        # before the first sink, which is made when the options are read
        self.assertLess(yaml.index("--sink-group"), yaml.index("--jpeg-sink="))
        patch = read(ROOT, "patches", "ustreamer", "0008-memsink-sink-group.patch")
        self.assertIn("fchown(sink->fd", patch)


class KernelAndSysctlTest(unittest.TestCase):
    def test_sysctls(self) -> None:
        lines = directives(read(OVERLAY, "usr", "lib", "sysctl.d", "70-hardening.conf"))
        self.assertEqual(sorted(re.sub(r"\s+", "", line) for line in lines), [
            "kernel.dmesg_restrict=1", "kernel.kptr_restrict=2", "kernel.yama.ptrace_scope=1"])

    def test_kernel_options(self) -> None:
        lines = set(directives(read(ROOT, "patches", "kernel", "rm10.config"))) | {
            l.strip() for l in read(ROOT, "patches", "kernel", "rm10.config").splitlines() if l.startswith("# CONFIG_")}
        for option in ("SLAB_FREELIST_HARDENED", "SLAB_FREELIST_RANDOM", "SHUFFLE_PAGE_ALLOCATOR",
                       "STACKPROTECTOR_STRONG", "ARM64_SW_TTBR0_PAN", "SCHED_STACK_END_CHECK", "RANDOMIZE_BASE",
                       "HARDENED_USERCOPY", "FORTIFY_SOURCE", "INIT_ON_ALLOC_DEFAULT_ON", "STRICT_DEVMEM",
                       "IO_STRICT_DEVMEM", "SECURITY", "SECURITY_YAMA", "DEBUG_FS_ALLOW_NONE"):
            self.assertIn("CONFIG_%s=y" % option, lines)
        for option in ("COMPAT", "LDISC_AUTOLOAD", "WL_ROCKCHIP"):
            self.assertIn("# CONFIG_%s is not set" % option, lines)


if __name__ == "__main__":
    unittest.main()
