# SPDX-FileCopyrightText: 2026 the Rackside OS authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""kvmd ATX plugin for the USB ATX board (a CDC-ACM serial device, /dev/ttyACM0 by default).

Installed by the rm10-extras package as kvmd/plugins/atx/usb.py and chosen with `kvmd.atx.type: usb`
(os/board/rm10/rootfs-overlay/usr/lib/kvmd/main.yaml). Protocol, one text line per command, ended by "\\n":

  GET_POWER_STATE   the board echoes "RCV: GET_POWER_STATE", then a line with 0 (off), 1 (on) or 2 (sleep)
  POWER_SW          short press of the power button; the board echoes it
  POWER_SW_FORCE n  press of the power button for n milliseconds (the long press); the board echoes it
  POWER_RESET       press of the reset button; the board echoes it

The board is optional: while it does not answer, the plugin reports `enabled: false` (the web hides the ATX
menu) and keeps trying, so plugging it in turns the controls on without a restart. Nothing the web sends
reaches the wire as text: the commands are the members of `Cmd`, and no other command can be built. The
board's firmware-update command is deliberately not there.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import copy
import enum
import functools
import os
import re
import select
import stat
import termios
import threading
import time
import tty

from typing import AsyncGenerator
from typing import Callable
from typing import Final

from ...logging import get_logger

from ... import aiotools

from ...yamlconf import Option
from ...yamlconf import Section

from . import AtxOperationError
from . import AtxIsBusyError
from . import BaseAtx


# =====
class BoardError(Exception):
    pass


class Cmd(enum.Enum):
    """The only commands this code can send. Anything else (the bootloader command above all) is not here."""

    GET_POWER_STATE = "GET_POWER_STATE"
    POWER_SW = "POWER_SW"
    POWER_SW_FORCE = "POWER_SW_FORCE"
    POWER_RESET = "POWER_RESET"


# The board's GET_POWER_STATE numbers; sleep is not "on" for the power LED (a power click wakes it)
_POWER: Final[dict[int, bool]] = {0: False, 1: True, 2: False}

_ACM_MAJORS: Final[tuple[int, ...]] = (166,)  # The kernel's number for ttyACM
_EXCHANGE_MAX: Final[int] = 4096  # Bytes read for one command
_LOST_AFTER: Final[int] = 3  # Failed polls in a row before the board counts as gone
_BACKOFF_MAX: Final[float] = 60.0
_HOLD_MS_MIN: Final[int] = 500
_HOLD_MS_MAX: Final[int] = 20000


def wire_line(cmd: Cmd, hold_ms: (int | None)=None) -> str:
    """The text of a command, without the line end. Only the forced press takes an argument, a number."""

    if not isinstance(cmd, Cmd):
        raise TypeError("not an ATX board command")
    if cmd is Cmd.POWER_SW_FORCE:
        if isinstance(hold_ms, bool) or not isinstance(hold_ms, int) or not (_HOLD_MS_MIN <= hold_ms <= _HOLD_MS_MAX):
            raise ValueError("the forced press needs a hold time in milliseconds")
        return f"{cmd.value} {hold_ms}"
    if hold_ms is not None:
        raise ValueError(f"{cmd.value} takes no argument")
    return cmd.value


def _wait_fd(fd: int, write: bool, timeout: float) -> bool:
    """poll(), not select(): select raises ValueError for a descriptor above 1023."""

    poller = select.poll()
    poller.register(fd, select.POLLOUT if write else select.POLLIN)
    return bool(poller.poll(max(timeout, 0) * 1000))


class Board:
    """The serial line of the board. Blocking, with a deadline on every call; the plugin runs it in a thread."""

    def __init__(self, path: str) -> None:
        self.__path = path
        self.__fd: (int | None) = None
        self.__ident: (tuple[int, int] | None) = None
        self.__lock = threading.Lock()
        self.__closing = False

    def identity(self) -> (tuple[int, int] | None):
        """Which node the path names now (it changes when the board is plugged again); None if there is none."""

        try:
            st = os.stat(self.__path)
        except OSError:
            return None
        return (st.st_rdev, st.st_ino)

    def close(self, wait: float=1.0) -> None:
        """For the shutdown: if a call still holds the line, it closes the line when it ends."""

        self.__closing = True
        if self.__lock.acquire(timeout=wait):
            try:
                self.__close()
            finally:
                self.__lock.release()

    def exchange(self, cmd: Cmd, hold_ms: (int | None)=None, timeout: float=1.0) -> int:
        """Sends one command and waits for its answer: the power state number of GET_POWER_STATE, else 0 once
        the board echoed the command. Raises BoardError for anything else. The line is kept open after a
        timeout (closing and opening it toggles DTR, which resets some boards) and closed after any error
        of the line itself, so the next call opens it again."""

        line = wire_line(cmd, hold_ms)
        with self.__lock:
            try:
                fd = self.__open()
                deadline = time.monotonic() + timeout
                termios.tcflush(fd, termios.TCIFLUSH)  # Drop what an earlier timed-out call left
                self.__write(fd, (line + "\n").encode("ascii"), deadline)
                return self.__read(fd, cmd, line, deadline)
            except BoardError:
                raise
            except (OSError, EOFError, ValueError, termios.error) as ex:
                self.__close()
                raise BoardError(f"serial line: {getattr(ex, 'strerror', None) or ex}") from ex
            finally:
                if self.__closing:
                    self.__close()

    # =====

    def __open(self) -> int:
        ident = self.identity()
        if ident is None:
            self.__close()
            raise BoardError("no such device")
        if self.__fd is not None:
            if ident == self.__ident:
                return self.__fd
            self.__close()  # Another node under the same name: the board was plugged again
        path = self.__path
        if not os.path.realpath(path).startswith("/dev/"):
            raise BoardError("the device is not under /dev")
        before = os.stat(path)
        if not stat.S_ISCHR(before.st_mode) or os.major(before.st_rdev) not in _ACM_MAJORS:
            raise BoardError("the device is not a serial ACM device")
        fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            after = os.fstat(fd)
            if (after.st_rdev, after.st_ino) != (before.st_rdev, before.st_ino) or not stat.S_ISCHR(after.st_mode):
                raise BoardError("the device changed while it was opened")
            if os.path.isdir("/proc/self/fd") and not os.readlink(f"/proc/self/fd/{fd}").startswith("/dev/"):
                raise BoardError("the device is not under /dev")
            attrs = termios.tcgetattr(fd)
            tty.cfmakeraw(attrs)  # Raw, and no echo (stty -echo)
            attrs[2] = (attrs[2] | termios.CLOCAL | termios.CREAD) & ~termios.HUPCL  # No DTR drop on close
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except BaseException:
            os.close(fd)
            raise
        self.__fd = fd
        self.__ident = (after.st_rdev, after.st_ino)
        return fd

    def __close(self) -> None:
        if self.__fd is not None:
            try:
                termios.tcflush(self.__fd, termios.TCIOFLUSH)  # Nothing to drain, so close() cannot wait
            except (OSError, termios.error):
                pass
            try:
                os.close(self.__fd)
            except OSError:
                pass
            self.__fd = None
            self.__ident = None

    def __write(self, fd: int, data: bytes, deadline: float) -> None:
        while data:
            left = deadline - time.monotonic()
            if left <= 0:
                raise BoardError("timeout writing to the board")
            if _wait_fd(fd, True, left):
                try:
                    data = data[os.write(fd, data):]
                except BlockingIOError:
                    pass

    def __read(self, fd: int, cmd: Cmd, line: str, deadline: float) -> int:
        buf = b""
        total = 0
        echoed = False
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                raise BoardError(f"no answer to {cmd.value}")
            if not _wait_fd(fd, False, left):
                continue
            try:
                chunk = os.read(fd, 256)
            except BlockingIOError:
                continue
            if not chunk:
                raise EOFError("the board closed the line")
            total += len(chunk)
            if total > _EXCHANGE_MAX:
                raise BoardError("too much data from the board")
            buf += chunk
            (*lines, buf) = buf.split(b"\n")
            for raw in lines:
                text = " ".join(raw.decode("ascii", errors="ignore").split())
                if text.startswith("RCV:"):
                    # The echo of a command; an echo of another one is stale
                    if " ".join(text[4:].split()) == line:
                        if cmd is not Cmd.GET_POWER_STATE:
                            return 0
                        echoed = True
                elif echoed and re.fullmatch(r"[0-9]{1,3}", text):
                    value = int(text)
                    if value not in _POWER:
                        raise BoardError(f"unknown power state {value}")
                    return value


# =====
def _valid_dev_path(arg: object) -> str:
    path = str(arg).strip()
    if not path.startswith("/dev/") or "\0" in path or ".." in path.split("/") or path.endswith("/"):
        raise ValueError(f"The device {path!r} must be a path under /dev")
    return path


def _valid_float(min_: float, max_: float) -> Callable[[object], float]:
    def valid(arg: object) -> float:
        value = float(arg)  # type: ignore
        if not (min_ <= value <= max_):
            raise ValueError(f"The argument {value!r} must be from {min_} to {max_}")
        return value
    return valid


# =====
class Plugin(BaseAtx):  # pylint: disable=too-many-instance-attributes
    def __init__(self, c: Section) -> None:
        super().__init__(c)

        self.__poll_interval: Final[float] = c.poll_interval
        self.__retry_interval: Final[float] = c.retry_interval
        self.__retry_max: Final[float] = max(c.retry_max, c.retry_interval)
        self.__timeout: Final[float] = c.timeout
        self.__click_delay: Final[float] = c.click_delay
        self.__hold_ms: Final[int] = int(round(c.long_click_delay * 1000))

        self.__board = Board(c.device)
        self.__executor = concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="atx-board")
        self.__lock = asyncio.Lock()  # Every use of the serial line, polls included

        self.__notifier = aiotools.AioNotifier()
        self.__region = aiotools.AioExclusiveRegion(AtxIsBusyError, self.__notifier)
        self.__act = ""  # "power" or "reset" while a press runs

        self.__present = False  # The board answered lately
        self.__power: (bool | None) = None
        self.__fails = 0
        self.__backoff = self.__retry_interval

    @classmethod
    def get_plugin_options(cls) -> dict:
        # TODO(board): once the board's VID:PID is read, a udev rule gives it a stable name (see
        # docs/dev/atx.md) and this default becomes that name.
        return {
            "device": Option("/dev/ttyACM0", type=_valid_dev_path),
            "poll_interval": Option(1.5, type=_valid_float(0.5, 30)),
            "retry_interval": Option(5.0, type=_valid_float(1, 60)),  # While no board answers, doubled up to retry_max
            "retry_max": Option(_BACKOFF_MAX, type=_valid_float(1, 600)),
            "timeout": Option(1.0, type=_valid_float(0.2, 5)),
            "click_delay": Option(0.5, type=_valid_float(0.1, 5)),  # Busy time of a short press
            "long_click_delay": Option(6.5, type=_valid_float(1, 20)),
        }

    async def get_state(self) -> dict:
        busy = self.__region.is_busy()
        return {
            "enabled": self.__present,
            "busy": busy,
            "acts": {
                "power": (busy and self.__act == "power"),
                "reset": (busy and self.__act == "reset"),
            },
            "leds": {
                "power": (self.__power is True),
                "hdd": False,  # The board has no disk LED
            },
        }

    async def trigger_state(self) -> None:
        self.__notifier.notify(1)

    async def poll_state(self) -> AsyncGenerator[dict]:
        prev: dict = {}
        while True:
            if (await self.__notifier.wait()) > 0:
                prev = {}
            new = await self.get_state()
            if new != prev:
                prev = copy.deepcopy(new)
                yield new

    async def systask(self) -> None:
        while True:
            ident = self.__board.identity()
            try:
                await self.__probe()
            except Exception:
                get_logger(0).exception("ATX board poll failed")
            await self.__sleep(ident)

    async def __sleep(self, ident: (tuple[int, int] | None)) -> None:
        """Between polls. While no board answers the wait doubles up to retry_max, so a device that is not the
        board is not written to all the time; another node under the path (a plug) ends the wait."""

        delay = self.__poll_interval
        if not self.__present:
            delay = self.__backoff  # 5 s, then 10, 20, ...
            self.__backoff = min(self.__backoff * 2, self.__retry_max)
        end = time.monotonic() + delay
        while (left := end - time.monotonic()) > 0:
            await asyncio.sleep(min(left, 1.0))
            if not self.__present and self.__board.identity() != ident:
                self.__backoff = self.__retry_interval
                return

    async def cleanup(self) -> None:
        self.__executor.shutdown(wait=False, cancel_futures=True)
        try:
            await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(None, self.__board.close), 5)
        except Exception:
            pass

    # =====

    async def power_on(self, wait: bool) -> None:
        if not self.__known_power():
            await self.click_power(wait)

    async def power_off(self, wait: bool) -> None:
        if self.__known_power():
            await self.click_power(wait)

    async def power_off_hard(self, wait: bool) -> None:
        if self.__known_power():
            await self.click_power_long(wait)

    async def power_reset_hard(self, wait: bool) -> None:
        if self.__known_power():
            await self.click_reset(wait)

    # =====

    async def click_power(self, wait: bool) -> None:
        await self.__click("power", "power", Cmd.POWER_SW, None, self.__click_delay, wait)

    async def click_power_long(self, wait: bool) -> None:
        await self.__click("power_long", "power", Cmd.POWER_SW_FORCE, self.__hold_ms, self.__hold_ms / 1000, wait)

    async def click_reset(self, wait: bool) -> None:
        await self.__click("reset", "reset", Cmd.POWER_RESET, None, self.__click_delay, wait)

    # =====

    def __known_power(self) -> bool:
        if not self.__present or self.__power is None:
            raise AtxOperationError("The ATX board is not connected")
        return self.__power

    async def __call(self, cmd: Cmd, hold_ms: (int | None), timeout: float, settle: float=0) -> int:
        """One use of the serial line. The lock is kept through the press, so a poll does not meet a board
        that is still busy with it and take it for gone."""

        async with self.__lock:
            value = await asyncio.get_running_loop().run_in_executor(
                self.__executor,
                functools.partial(self.__board.exchange, cmd, hold_ms, timeout),
            )
            if settle > 0:
                await asyncio.sleep(settle)
            return value

    async def __probe(self) -> None:
        before = (self.__present, self.__power)
        try:
            value = await self.__call(Cmd.GET_POWER_STATE, None, self.__timeout)
        except BoardError as ex:
            self.__fails += 1
            if self.__fails >= _LOST_AFTER and self.__present:
                get_logger(0).warning("ATX board lost: %s", ex)
                self.__present = False
                self.__power = None
        else:
            self.__fails = 0
            self.__backoff = self.__retry_interval
            if not self.__present:
                get_logger(0).info("ATX board found")
            self.__present = True
            self.__power = _POWER[value]
        if (self.__present, self.__power) != before:
            self.__notifier.notify()

    @aiotools.atomic_fg
    async def __click(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        name: str,
        act: str,
        cmd: Cmd,
        hold_ms: (int | None),
        delay: float,
        wait: bool,
    ) -> None:

        if not self.__present:
            raise AtxOperationError("The ATX board is not connected")
        if wait:
            with self.__region:
                await self.__inner_click(name, act, cmd, hold_ms, delay)
        else:
            await aiotools.run_region_task(
                f"Can't perform ATX {name} click or operation was not completed",
                self.__region, self.__inner_click, name, act, cmd, hold_ms, delay,
            )

    @aiotools.atomic_fg
    async def __inner_click(  # pylint: disable=too-many-arguments,too-many-positional-arguments
        self,
        name: str,
        act: str,
        cmd: Cmd,
        hold_ms: (int | None),
        delay: float,
    ) -> None:

        self.__act = act
        try:
            # The board may answer a forced press only when it ends
            ack = self.__timeout + (delay if cmd is Cmd.POWER_SW_FORCE else 0)
            await self.__call(cmd, hold_ms, ack, delay)
        except BoardError as ex:
            raise AtxOperationError(f"The ATX board did not take the {name} click: {ex}") from ex
        finally:
            self.__act = ""
            self.__notifier.notify()
        get_logger(0).info("Clicked ATX button %r", name)
