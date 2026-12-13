"""Checks of the USB ATX board's kvmd plugin against a fake board on a pty. kvmd is not needed: the few
modules the plugin imports from it are stubbed here, with the semantics of the real ones."""

import asyncio
import importlib.util
import os
import select
import sys
import tempfile
import termios
import threading
import time
import types
import unittest
import unittest.mock

from types import SimpleNamespace


# ===== The kvmd modules the plugin uses
class _Notifier:
    def __init__(self) -> None:
        self.__queue: asyncio.Queue = asyncio.Queue()

    def notify(self, mask: int = 0) -> None:
        self.__queue.put_nowait(mask)

    async def wait(self, timeout: (float | None) = None) -> int:
        mask = await self.__queue.get()
        while not self.__queue.empty():
            mask |= await self.__queue.get()
        return mask


class _Region:
    def __init__(self, exc_type: type, notifier: (_Notifier | None) = None) -> None:
        self.exc_type = exc_type
        self.__notifier = notifier
        self.__busy = False

    def is_busy(self) -> bool:
        return self.__busy

    def __enter__(self) -> None:
        if self.__busy:
            raise self.exc_type()
        self.__busy = True
        if self.__notifier:
            self.__notifier.notify()

    def __exit__(self, *_: object) -> None:
        self.__busy = False
        if self.__notifier:
            self.__notifier.notify()


async def _run_region_task(msg: str, region: _Region, func, *args) -> None:  # type: ignore
    entered: asyncio.Future = asyncio.Future()

    async def wrapper() -> None:
        try:
            with region:
                entered.set_result(None)
                await func(*args)
        except region.exc_type:
            raise
        except Exception:
            pass

    task = asyncio.create_task(wrapper())
    _BACKGROUND.append(task)
    await asyncio.wait([entered, task], return_when=asyncio.FIRST_COMPLETED)
    if not entered.done():
        task.result()


def _atomic_fg(func):  # type: ignore
    async def wrapper(*args, **kwargs):  # type: ignore
        return await asyncio.shield(func(*args, **kwargs))
    return wrapper


_BACKGROUND: list = []


class _Option:
    def __init__(self, default: object, type: object = None) -> None:  # pylint: disable=redefined-builtin
        self.default = default
        self.type = type


def _load():  # type: ignore
    names = ["kvmd", "kvmd.plugins", "kvmd.plugins.atx", "kvmd.logging", "kvmd.aiotools", "kvmd.yamlconf"]
    saved = {name: sys.modules.get(name) for name in names + ["kvmd.plugins.atx.usb"]}

    def mod(name: str, **attrs: object) -> types.ModuleType:
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    class AtxOperationError(Exception):
        pass

    class AtxIsBusyError(Exception):
        pass

    class BaseAtx:
        def __init__(self, c: object) -> None:
            pass

    class _Log:
        def __getattr__(self, _: str):  # type: ignore
            return lambda *a, **k: None

    mod("kvmd").__path__ = []  # type: ignore
    mod("kvmd.plugins").__path__ = []  # type: ignore
    atx = mod("kvmd.plugins.atx", AtxOperationError=AtxOperationError, AtxIsBusyError=AtxIsBusyError, BaseAtx=BaseAtx)
    atx.__path__ = []  # type: ignore
    mod("kvmd.logging", get_logger=lambda *_: _Log())
    aio = mod("kvmd.aiotools", AioNotifier=_Notifier, AioExclusiveRegion=_Region,
              run_region_task=_run_region_task, atomic_fg=_atomic_fg)
    mod("kvmd.yamlconf", Option=_Option, Section=object)
    sys.modules["kvmd"].aiotools = aio  # type: ignore
    path = os.path.join(os.path.dirname(__file__), "..", "kvmd-plugins", "atx", "usb.py")
    spec = importlib.util.spec_from_file_location("kvmd.plugins.atx.usb", path)
    assert spec and spec.loader
    usb = importlib.util.module_from_spec(spec)
    sys.modules["kvmd.plugins.atx.usb"] = usb
    try:
        spec.loader.exec_module(usb)
    finally:
        for (name, old) in saved.items():
            if old is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = old
    return (usb, AtxOperationError, AtxIsBusyError)


(usb, AtxOperationError, AtxIsBusyError) = _load()


# ===== The fake board
class FakeBoard:
    """A pty pair: the plugin opens the slave like a /dev/ttyACM0, this thread is the board behind it."""

    def __init__(self) -> None:
        (self.master, self.slave) = os.openpty()
        self.path = os.ttyname(self.slave)
        self.power = 1
        self.silent = False
        self.echo = True
        self.extra_before: list[str] = []
        self.press_delay = 0.0
        self.log: list[tuple[float, str]] = []
        self.__stop = False
        self.__thread = threading.Thread(target=self.__run, daemon=True)
        self.__thread.start()

    def lines(self, prefix: str = "") -> list[str]:
        return [line for (_, line) in self.log if line.startswith(prefix)]

    def __send(self, text: str) -> None:
        os.write(self.master, (text + "\r\n").encode())

    def __run(self) -> None:
        buf = b""
        while not self.__stop:
            (ready, _, _) = select.select([self.master], [], [], 0.05)
            if not ready:
                continue
            try:
                chunk = os.read(self.master, 256)
            except OSError:
                return
            buf += chunk
            while b"\n" in buf:
                (raw, buf) = buf.split(b"\n", 1)
                line = raw.decode().strip()
                self.log.append((time.monotonic(), line))
                if self.silent:
                    continue
                for extra in self.extra_before:
                    self.__send(extra)
                if self.echo:
                    self.__send("RCV: " + line)
                if line == "GET_POWER_STATE":
                    self.__send(str(self.power))
                elif self.press_delay:
                    time.sleep(self.press_delay)

    def close(self) -> None:
        self.__stop = True
        self.__thread.join(1)
        for fd in (self.master, self.slave):
            try:
                os.close(fd)
            except OSError:
                pass


def config(path: str, **change: object) -> SimpleNamespace:
    return SimpleNamespace(**{
        "device": path, "poll_interval": 0.05, "retry_interval": 0.05, "retry_max": 0.2, "timeout": 0.5,
        "click_delay": 0.05, "long_click_delay": 0.6, **change,
    })


def acm_like(fake: FakeBoard):  # type: ignore
    """The pty is not a ttyACM: let the plugin's major number check accept this one."""
    return unittest.mock.patch.object(usb, "_ACM_MAJORS", (os.major(os.stat(fake.path).st_rdev),))


def open_fds() -> int:
    return len(os.listdir("/dev/fd"))


class BoardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeBoard()
        patch = acm_like(self.fake)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.fake.close)
        self.board = usb.Board(self.fake.path)
        self.addCleanup(self.board.close)

    def test_state_after_the_echo(self) -> None:
        for number in (0, 1, 2):
            self.fake.power = number
            self.assertEqual(self.board.exchange(usb.Cmd.GET_POWER_STATE), number)
        self.assertEqual(self.fake.lines(), ["GET_POWER_STATE"] * 3)

    def test_a_number_without_the_echo_is_not_the_board(self) -> None:
        self.fake.echo = False
        with self.assertRaises(usb.BoardError):
            self.board.exchange(usb.Cmd.GET_POWER_STATE, timeout=0.2)

    def test_junk_and_stale_echo_are_skipped(self) -> None:
        self.fake.power = 2
        self.fake.extra_before = ["", "boot banner", "RCV: POWER_SW"]
        self.assertEqual(self.board.exchange(usb.Cmd.GET_POWER_STATE), 2)

    def test_unknown_power_state_is_an_error(self) -> None:
        self.fake.power = 7
        with self.assertRaises(usb.BoardError):
            self.board.exchange(usb.Cmd.GET_POWER_STATE)

    def test_a_press_is_done_at_its_echo(self) -> None:
        self.assertEqual(self.board.exchange(usb.Cmd.POWER_SW), 0)
        self.assertEqual(self.board.exchange(usb.Cmd.POWER_SW_FORCE, 6500), 0)
        self.assertEqual(self.board.exchange(usb.Cmd.POWER_RESET), 0)
        self.assertEqual(self.fake.lines(), ["POWER_SW", "POWER_SW_FORCE 6500", "POWER_RESET"])

    def test_a_press_without_an_echo_fails(self) -> None:
        self.fake.echo = False
        with self.assertRaises(usb.BoardError):
            self.board.exchange(usb.Cmd.POWER_SW, timeout=0.2)

    def test_timeout_is_bounded_and_the_line_comes_back(self) -> None:
        self.fake.silent = True
        started = time.monotonic()
        with self.assertRaises(usb.BoardError):
            self.board.exchange(usb.Cmd.GET_POWER_STATE, timeout=0.2)
        self.assertLess(time.monotonic() - started, 1.0)
        self.fake.silent = False
        self.assertEqual(self.board.exchange(usb.Cmd.GET_POWER_STATE), 1)

    def test_a_late_answer_does_not_pass_for_the_next(self) -> None:
        self.fake.silent = True
        with self.assertRaises(usb.BoardError):
            self.board.exchange(usb.Cmd.GET_POWER_STATE, timeout=0.1)
        self.fake.silent = False
        self.fake.power = 0
        self.assertEqual(self.board.exchange(usb.Cmd.GET_POWER_STATE), 0)

    def test_the_echo_of_another_command_does_not_count(self) -> None:
        self.fake.extra_before = ["9"]
        self.fake.echo = False
        with self.assertRaises(usb.BoardError):
            self.board.exchange(usb.Cmd.GET_POWER_STATE, timeout=0.2)

    def test_the_total_read_is_bounded(self) -> None:
        self.fake.extra_before = ["x" * 200] * 30
        with self.assertRaises(usb.BoardError) as ctx:
            self.board.exchange(usb.Cmd.GET_POWER_STATE, timeout=2)
        self.assertIn("too much", str(ctx.exception))

    def test_a_timeout_keeps_the_line_and_hupcl_is_off(self) -> None:
        self.fake.silent = True
        with unittest.mock.patch.object(usb.os, "open", wraps=os.open) as opened:
            for _ in range(3):
                with self.assertRaises(usb.BoardError):
                    self.board.exchange(usb.Cmd.GET_POWER_STATE, timeout=0.1)
            self.assertEqual(opened.call_count, 1)  # No close and open: DTR stays up
        self.assertEqual(termios.tcgetattr(self.fake.slave)[2] & termios.HUPCL, 0)

    def test_not_an_acm_device_is_refused(self) -> None:
        with unittest.mock.patch.object(usb, "_ACM_MAJORS", (166,)):
            with self.assertRaises(usb.BoardError):
                self.board.exchange(usb.Cmd.GET_POWER_STATE)
        self.assertEqual(self.fake.log, [])

    def test_line_errors_close_the_line(self) -> None:
        self.board.exchange(usb.Cmd.GET_POWER_STATE)
        base = open_fds()
        for (name, error) in (("tcflush", termios.error(5, "Input/output error")),
                              ("tcgetattr", termios.error(25, "Inappropriate ioctl for device"))):
            with self.subTest(name):
                self.board.close()
                before = open_fds()
                with unittest.mock.patch.object(usb.termios, name, side_effect=error):
                    with self.assertRaises(usb.BoardError):
                        self.board.exchange(usb.Cmd.GET_POWER_STATE)
                self.assertLessEqual(open_fds(), before)  # No descriptor left behind
        self.board.close()
        self.assertLessEqual(open_fds(), base)

    def test_a_high_descriptor_works(self) -> None:
        import fcntl
        import resource
        (soft, hard) = resource.getrlimit(resource.RLIMIT_NOFILE)
        if hard != resource.RLIM_INFINITY and hard < 1300:
            self.skipTest("cannot raise the descriptor limit")
        resource.setrlimit(resource.RLIMIT_NOFILE, (max(soft, 1300), hard))
        self.addCleanup(resource.setrlimit, resource.RLIMIT_NOFILE, (soft, hard))
        real = os.open

        def high(*args: object) -> int:
            fd = real(*args)  # type: ignore
            try:
                return fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 1100)
            finally:
                os.close(fd)

        with unittest.mock.patch.object(usb.os, "open", side_effect=high):
            self.assertEqual(self.board.exchange(usb.Cmd.GET_POWER_STATE), 1)  # select() would raise ValueError
        with unittest.mock.patch.object(usb.select, "poll", side_effect=ValueError("bad")):
            with self.assertRaises(usb.BoardError):
                self.board.exchange(usb.Cmd.GET_POWER_STATE)

    def test_device_outside_dev_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            link = os.path.join(tmp, "tty")
            os.symlink("/etc/hostname", link)
            with self.assertRaises(usb.BoardError):
                usb.Board(link).exchange(usb.Cmd.GET_POWER_STATE)

    def test_symlink_into_dev_is_followed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            link = os.path.join(tmp, "atx-board")
            os.symlink(self.fake.path, link)
            board = usb.Board(link)
            self.addCleanup(board.close)
            self.assertEqual(board.exchange(usb.Cmd.GET_POWER_STATE), 1)


class AllowlistTest(unittest.TestCase):
    def test_only_four_commands_exist(self) -> None:
        self.assertEqual(
            {c.value for c in usb.Cmd},
            {"GET_POWER_STATE", "POWER_SW", "POWER_SW_FORCE", "POWER_RESET"},
        )

    def test_strings_cannot_be_sent(self) -> None:
        for text in ("UPDATE", "GET_SN", "POWER_SW\nUPDATE", "POWER_SW"):
            with self.assertRaises(TypeError):
                usb.wire_line(text)  # type: ignore
        with self.assertRaises(TypeError):
            usb.Board("/dev/null").exchange("UPDATE")  # type: ignore

    def test_wire_text(self) -> None:
        self.assertEqual(usb.wire_line(usb.Cmd.GET_POWER_STATE), "GET_POWER_STATE")
        self.assertEqual(usb.wire_line(usb.Cmd.POWER_SW_FORCE, 6500), "POWER_SW_FORCE 6500")

    def test_arguments_are_checked(self) -> None:
        for (cmd, hold) in ((usb.Cmd.POWER_SW_FORCE, None), (usb.Cmd.POWER_SW_FORCE, "6500 UPDATE"),
                            (usb.Cmd.POWER_SW_FORCE, True), (usb.Cmd.POWER_SW_FORCE, 10),
                            (usb.Cmd.POWER_SW_FORCE, 10 ** 9), (usb.Cmd.POWER_SW, 100)):
            with self.assertRaises(ValueError):
                usb.wire_line(cmd, hold)  # type: ignore

    def test_options(self) -> None:
        options = usb.Plugin.get_plugin_options()
        self.assertEqual(options["device"].default, "/dev/ttyACM0")
        self.assertEqual(options["long_click_delay"].default, 6.5)
        valid = options["device"].type
        self.assertEqual(valid("/dev/atx-board"), "/dev/atx-board")
        for bad in ("ttyACM0", "/tmp/tty", "/dev/../etc/passwd", "/dev/", "/dev/tty\0", "/devious"):
            with self.assertRaises(ValueError):
                valid(bad)
        with self.assertRaises(ValueError):
            options["timeout"].type(60)


class PluginTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        _BACKGROUND.clear()
        self.fake = FakeBoard()
        patch = acm_like(self.fake)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.fake.close)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.link = os.path.join(self.tmp.name, "atx-board")
        os.symlink(self.fake.path, self.link)

    async def start(self, **change: object):  # type: ignore
        plugin = usb.Plugin(config(self.link, **change))
        task = asyncio.create_task(plugin.systask())

        async def stop() -> None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await asyncio.gather(*_BACKGROUND, return_exceptions=True)
            _BACKGROUND.clear()
            await plugin.cleanup()

        self.addAsyncCleanup(stop)
        return plugin

    async def until(self, plugin, check) -> dict:  # type: ignore
        for _ in range(100):
            state = await plugin.get_state()
            if check(state):
                return state
            await asyncio.sleep(0.05)
        self.fail(f"state never matched: {state}")

    async def test_state_follows_the_board(self) -> None:
        plugin = await self.start()
        self.assertFalse((await plugin.get_state())["enabled"])
        state = await self.until(plugin, lambda s: s["enabled"])
        self.assertEqual(state, {
            "enabled": True, "busy": False, "acts": {"power": False, "reset": False},
            "leds": {"power": True, "hdd": False},
        })
        for (number, led) in ((0, False), (2, False), (1, True)):
            self.fake.power = number
            await self.until(plugin, lambda s, led=led: s["leds"]["power"] is led)

    async def test_poll_state_reports_changes(self) -> None:
        plugin = await self.start()
        states = plugin.poll_state()
        first = await asyncio.wait_for(anext(states), 2)
        while not first["enabled"]:
            first = await asyncio.wait_for(anext(states), 2)
        self.fake.power = 0
        nxt = await asyncio.wait_for(anext(states), 2)
        self.assertFalse(nxt["leds"]["power"])
        await states.aclose()

    async def test_no_board_is_clean(self) -> None:
        plugin = usb.Plugin(config("/dev/atx-board-does-not-exist"))
        task = asyncio.create_task(plugin.systask())
        self.addCleanup(plugin.cleanup)
        await asyncio.sleep(0.4)
        self.assertFalse(task.done())  # kvmd's deadly task: it must not end
        task.cancel()
        self.assertEqual((await plugin.get_state())["enabled"], False)
        for call in (plugin.click_power, plugin.click_power_long, plugin.click_reset,
                     plugin.power_on, plugin.power_off, plugin.power_off_hard, plugin.power_reset_hard):
            with self.assertRaises(AtxOperationError):
                await call(True)

    async def test_unplug_and_replug(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        self.fake.silent = True  # The line stays open but the board is gone
        state = await self.until(plugin, lambda s: not s["enabled"])
        self.assertFalse(state["leds"]["power"])
        with self.assertRaises(AtxOperationError):
            await plugin.click_power(True)
        self.fake.silent = False
        await self.until(plugin, lambda s: s["enabled"])
        self.assertEqual(self.fake.lines("POWER_SW"), [])

    async def test_node_removed_and_back_on_another_one(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        os.unlink(self.link)
        self.fake.close()
        await self.until(plugin, lambda s: not s["enabled"])
        again = FakeBoard()
        self.addCleanup(again.close)
        again.power = 0
        os.symlink(again.path, self.link)
        await self.until(plugin, lambda s: s["enabled"] and not s["leds"]["power"])

    async def test_line_errors_end_in_a_clean_state(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        before = open_fds()
        for (name, error) in (("tcflush", termios.error(5, "Input/output error")),
                              ("tcgetattr", termios.error(25, "Inappropriate ioctl for device"))):
            with unittest.mock.patch.object(usb.termios, name, side_effect=error):
                if name == "tcgetattr":
                    plugin._Plugin__board.close()  # type: ignore  # The next poll opens the line again
                await self.until(plugin, lambda s: not s["enabled"])
                with self.assertRaises(AtxOperationError):  # Not a termios.error, not an HTTP 500
                    await plugin.click_power(True)
                with self.assertRaises(AtxOperationError):
                    await plugin.power_off(True)
            await self.until(plugin, lambda s: s["enabled"])
        self.assertLessEqual(open_fds(), before)

    async def test_a_device_that_never_answers_is_probed_less_and_less(self) -> None:
        self.fake.silent = True
        plugin = await self.start(timeout=0.05, retry_interval=0.05, retry_max=0.4)
        await asyncio.sleep(1.5)
        self.assertFalse((await plugin.get_state())["enabled"])
        self.assertLess(len(self.fake.lines("GET_POWER_STATE")), 12)  # Every 0.05 s would be 30

    async def test_the_wait_starts_at_the_retry_interval_and_doubles(self) -> None:
        self.fake.silent = True
        await self.start(timeout=0.05, retry_interval=0.2, retry_max=0.8)
        await asyncio.sleep(2.6)
        times = [t for (t, _) in self.fake.log]
        gaps = [b - a - 0.05 for (a, b) in zip(times, times[1:])]  # The wait: the gap less the probe's timeout
        self.assertGreaterEqual(len(gaps), 4)
        for (got, want) in zip(gaps, (0.2, 0.4, 0.8, 0.8)):
            self.assertAlmostEqual(got, want, delta=0.12)

    async def test_a_cancelled_click_does_not_free_the_board_for_a_second_press(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        self.fake.press_delay = 0.0
        task = asyncio.create_task(plugin.click_power_long(True))
        await asyncio.sleep(0.2)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        self.assertTrue((await plugin.get_state())["busy"])  # The press still runs
        with self.assertRaises(AtxIsBusyError):
            await plugin.click_power(True)
        await self.until(plugin, lambda s: not s["busy"])
        self.assertEqual(self.fake.lines("POWER_"), ["POWER_SW_FORCE 600"])

    async def test_power_on_presses_only_when_off(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        await plugin.power_on(True)
        self.assertEqual(self.fake.lines("POWER_"), [])
        self.fake.power = 0
        await self.until(plugin, lambda s: not s["leds"]["power"])
        await plugin.power_on(True)
        self.assertEqual(self.fake.lines("POWER_"), ["POWER_SW"])

    async def test_power_off_presses_only_when_on(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["leds"]["power"])
        await plugin.power_off(True)
        self.assertEqual(self.fake.lines("POWER_"), ["POWER_SW"])
        self.fake.power = 0
        await self.until(plugin, lambda s: not s["leds"]["power"])
        await plugin.power_off(True)
        await plugin.power_off_hard(True)
        await plugin.power_reset_hard(True)
        self.assertEqual(self.fake.lines("POWER_"), ["POWER_SW"])

    async def test_hard_actions_when_on(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["leds"]["power"])
        await plugin.power_off_hard(True)
        await plugin.power_reset_hard(True)
        self.assertEqual(self.fake.lines("POWER_"), ["POWER_SW_FORCE 600", "POWER_RESET"])

    async def test_clicks_do_not_look_at_the_power_state(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        self.fake.power = 0
        await plugin.click_power(True)
        await plugin.click_reset(True)
        await plugin.click_power_long(True)
        self.assertEqual(self.fake.lines("POWER_"), ["POWER_SW", "POWER_RESET", "POWER_SW_FORCE 600"])

    async def test_sleep_counts_as_off_for_power_on(self) -> None:
        self.fake.power = 2
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        await plugin.power_on(True)
        self.assertEqual(self.fake.lines("POWER_"), ["POWER_SW"])

    async def test_busy_during_a_press(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        await plugin.click_power_long(False)
        state = await plugin.get_state()
        self.assertTrue(state["busy"])
        self.assertEqual(state["acts"], {"power": True, "reset": False})
        with self.assertRaises(AtxIsBusyError):
            await plugin.click_reset(False)
        await self.until(plugin, lambda s: not s["busy"])
        self.assertEqual(self.fake.lines("POWER_"), ["POWER_SW_FORCE 600"])

    async def test_polls_wait_for_a_press(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        await plugin.click_power_long(False)
        await self.until(plugin, lambda s: not s["busy"])
        press = next(t for (t, line) in self.fake.log if line == "POWER_SW_FORCE 600")
        inside = [line for (t, line) in self.fake.log if press < t < press + 0.55]
        self.assertEqual(inside, [])  # No poll between the press and the end of its hold
        self.assertEqual(self.fake.lines("UPDATE"), [])

    async def test_a_lost_press_is_a_clean_error(self) -> None:
        plugin = await self.start(timeout=0.2)
        await self.until(plugin, lambda s: s["enabled"])
        self.fake.echo = False
        with self.assertRaises(AtxOperationError):
            await plugin.click_power(True)
        self.assertFalse((await plugin.get_state())["busy"])

    async def test_only_known_lines_reach_the_board(self) -> None:
        plugin = await self.start()
        await self.until(plugin, lambda s: s["enabled"])
        await plugin.click_power(True)
        await plugin.click_power_long(True)
        await plugin.click_reset(True)
        known = ("GET_POWER_STATE", "POWER_SW", "POWER_SW_FORCE 600", "POWER_RESET")
        self.assertTrue(all(line in known for (_, line) in self.fake.log), self.fake.log)


if __name__ == "__main__":
    unittest.main()
