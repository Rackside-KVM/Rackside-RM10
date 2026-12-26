"""Static checks of the hardening that needs the device to prove: unit limits, device node access, groups,
sysctls and kernel options. They read the files that go into the image; what the device does with them is
in docs/dev/device-tests.md ("Hardening")."""

import glob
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

    def test_wpa_supplicant_can_answer_the_pages(self) -> None:
        # Without CAP_DAC_OVERRIDE it reaches the pages' reply sockets only through the "other" bits: the folder
        # must be searchable, and the umask must not let "other" write a socket before it is connected.
        self.assertNotIn("CAP_DAC_OVERRIDE", DROP_INS["wpa_supplicant@"][1])
        unit = {}
        for line in directives(read(ROOT, "os", "package", "rm10-extras", "rm10-extras.service")):
            key, _sep, value = line.partition("=")
            unit[key] = value
        self.assertEqual(unit.get("RuntimeDirectory"), "rm10-extras/wpa")
        self.assertEqual(unit.get("RuntimeDirectoryMode"), "0711")
        self.assertTrue(int(unit.get("UMask", "0022"), 8) & 0o002, "the umask must keep \"other\" from writing")

    def test_the_control_folder_is_the_one_the_pages_use(self) -> None:
        # rm10extras/wpa.py drops replies that do not come from /run/wpa_supplicant/<interface>.
        for path in (("os", "board", "rm10", "rootfs-overlay", "usr", "libexec", "rm10", "network-state"),
                     ("src", "rm10-extras", "helpers", "net-apply")):
            with self.subTest(path=path[-1]):
                self.assertIn("ctrl_interface=DIR=/run/wpa_supplicant GROUP=netdev", read(ROOT, *path))
        self.assertIn('ctrl_dir: str = "/run/wpa_supplicant"', read(ROOT, "src", "rm10-extras", "rm10extras", "wpa.py"))

    def test_no_option_that_needs_a_namespace(self) -> None:
        for unit, (path, _caps) in DROP_INS.items():
            with self.subTest(unit=unit):
                for key in options(path):
                    self.assertNotIn(key, NAMESPACE_OPTIONS + MOUNT_OPTIONS)

    def test_the_drop_ins_are_for_real_units(self) -> None:
        # The units come from packages (kvmd's, Buildroot's wpa_supplicant) or from the repository. A drop-in on a
        # name that is not a unit does nothing, so each name is checked: the repository's units by their file, the
        # others by the preset that enables them (os/.../system-preset/20-rm10.preset).
        preset = read(SYSTEMD, "..", "system-preset", "20-rm10.preset")
        in_repo = {
            "lt86102d": os.path.join(ROOT, "os", "package", "lt86102d", "lt86102d.service"),
            "rm10-ap": os.path.join(SYSTEMD, "rm10-ap.service"),
        }
        for unit, (path, _caps) in DROP_INS.items():
            with self.subTest(unit=unit):
                self.assertEqual(path.split("/")[0], unit + ".service.d")
                if unit in in_repo:
                    self.assertTrue(os.path.isfile(in_repo[unit]), in_repo[unit])
                else:
                    self.assertRegex(preset, r"(?m)^enable %s\.service\b" % re.escape(unit))
                self.assertTrue(os.path.isfile(os.path.join(SYSTEMD, path)))
        # Nothing else in the folders of the units: no stray drop-in on a name that is not in the list.
        mine = {path.split("/")[0] for path, _caps in DROP_INS.values()}
        for name in os.listdir(SYSTEMD):
            if name.endswith(".service.d") and glob.glob(os.path.join(SYSTEMD, name, "*-sandbox.conf")):
                self.assertIn(name, mine)

    def test_nothing_that_uses_sudo_gets_no_new_privileges(self) -> None:
        # kvmd, the extras and the front screen run sudo (setuid): NoNewPrivileges would stop it.
        for name in SUDO_UNITS + ("kvmd.service",):
            folder = os.path.join(SYSTEMD, name + ".d")
            # A limit is the only thing that may be there: most sandbox options turn no_new_privs on by themselves
            for conf in (os.listdir(folder) if os.path.isdir(folder) else []):
                with open(os.path.join(folder, conf)) as f:
                    keys = {line.split("=")[0].strip() for line in f if "=" in line and not line.startswith("#")}
                self.assertEqual(keys - {"LimitRTPRIO"}, set(), name)
        for name in SUDO_UNITS:
            for path in (os.path.join(ROOT, "os", "package", "rm10-extras", name),
                         os.path.join(ROOT, "os", "package", "rm10-screen", name)):
                if os.path.isfile(path):
                    self.assertNotIn("NoNewPrivileges", read(path))
        # The units with a drop-in whose file is in the repository, and the helper they run, do not use sudo.
        for path in (os.path.join(ROOT, "os", "package", "lt86102d", "lt86102d.service"),
                     os.path.join(SYSTEMD, "rm10-ap.service"),
                     os.path.join(OVERLAY, "usr", "libexec", "rm10", "ap-iface")):
            self.assertNotIn("sudo", read(path), path)

    def test_the_filters_are_in_the_image(self) -> None:
        # systemd ignores these directives when it is built without libseccomp (and says so in the journal at
        # a compile time warning): the defconfig must have the package whenever a drop-in uses one.
        keys = ("SystemCallFilter", "SystemCallArchitectures", "SystemCallErrorNumber", "RestrictAddressFamilies",
                "LockPersonality", "RestrictRealtime", "RestrictSUIDSGID", "MemoryDenyWriteExecute")
        used = {key for path, _caps in DROP_INS.values() for key in options(path) if key in keys}
        self.assertTrue(used)
        defconfig = directives(read(ROOT, "os", "configs", "rm10_defconfig"))
        self.assertIn("BR2_PACKAGE_LIBSECCOMP=y", defconfig, "unit directives that need seccomp: %s" % sorted(used))
        # and the build cleans systemd when that changes, since Buildroot does not
        # (the script's text is inside a quoted string, so the dollar signs are escaped there)
        lines = [line.strip() for line in read(ROOT, "scripts", "build-os.sh").splitlines()]
        self.assertIn('[ \\"\\$(cat $out/.systemd-seccomp 2>/dev/null)\\" = \\"\\$seccomp\\" ] || make -s O=$out systemd-dirclean', lines)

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

    def test_the_group_has_a_fixed_gid_so_no_other_group_moves(self) -> None:
        # A group line with an automatic gid takes a number in table order and shifts every group after it; files
        # owned by group number (the TLS key on /userdata) would then belong to another group.
        text = read(ROOT, "os", "package", "kvmd", "kvmd.mk")
        self.assertRegex(text, r"(?m)^\t- - %s [1-9][0-9]* - - - - -$" % GROUP)

    def test_the_tls_key_is_given_to_its_group_by_name_at_boot(self) -> None:
        text = read(OVERLAY, "usr", "libexec", "rm10", "kvmd-state")
        self.assertIn('chown "root:kvmd-nginx"', text)
        self.assertIn("tls server.key 0440", text)
        self.assertIn("tls server.crt 0444", text)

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
        patch = read(ROOT, "patches", "ustreamer", "0008-memsink-sink-group.patch")
        self.assertIn("fchown(sink->fd", patch)
        # made 0600, given the group, and only then the configured mode; a failure stops the start
        self.assertIn("(regroup ? 0600 : mode)", patch)
        self.assertLess(patch.index("fchown(sink->fd"), patch.index("fchmod(sink->fd, mode)"))
        self.assertIn("exit(1)", patch)


class KernelAndSysctlTest(unittest.TestCase):
    def test_sysctls(self) -> None:
        lines = directives(read(OVERLAY, "usr", "lib", "sysctl.d", "70-hardening.conf"))
        self.assertEqual(sorted(re.sub(r"\s+", "", line) for line in lines), [
            "kernel.dmesg_restrict=1", "kernel.kptr_restrict=2", "kernel.yama.ptrace_scope=1"])

    def test_page_shuffle_is_turned_on_at_boot(self) -> None:
        # CONFIG_SHUFFLE_PAGE_ALLOCATOR does nothing until page_alloc.shuffle=1 is on the command line.
        patch = read(ROOT, "patches", "kernel", "0001-rm10-board.patch")
        self.assertRegex(patch, r'bootargs = "[^"]*\bpage_alloc\.shuffle=1[^"]*";')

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
