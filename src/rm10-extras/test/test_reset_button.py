"""Checks of the reset button's daemon (usr/libexec/rm10/reset-button of the image): the hold of 10 s, the bursts of short
presses, the opening gesture, the confirm bursts and the view file for the front screen. The logic is a class that is fed
events and ticks (no device, no clock), the shell around it runs here against a scratch tree, and one test runs the
image's own auth-apply under it. The script lives in the repository's os/ folder: the image build runs this test from a
copy of this folder alone, and then there is nothing to check, so it skips."""

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import stat
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
HELPERS = os.path.join(HERE, "..", "helpers")
OVERLAY = os.path.join(HERE, "..", "..", "..", "os", "board", "rm10", "rootfs-overlay")
SCRIPT = os.path.join(OVERLAY, "usr", "libexec", "rm10", "reset-button")
UNIT = os.path.join(OVERLAY, "usr", "lib", "systemd", "system", "reset-button.service")

EV_KEY = 1
KEY = 408

SHIM = r'''
import importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("auth_apply", os.path.join(os.environ["SHIM_HELPERS"], "auth-apply"))
spec = importlib.util.spec_from_loader("auth_apply", loader)
mod = importlib.util.module_from_spec(spec)
loader.exec_module(mod)
run = os.environ["SHIM_RUN"]
mod.PRESENCE = run + "/presence.json"
mod.FLAG = run + "/web-setup"
mod.PRESENCE_DIR = run + "/presence"
mod.CLAIMS = run + "/presence/claims.json"
mod.CLAIMS_LOCK = run + "/presence/lock"
mod.direct_root = lambda: True
sys.argv = ["auth-apply"] + sys.argv[1:]
mod.main()
'''


def load():  # type: ignore[no-untyped-def]
    loader = importlib.machinery.SourceFileLoader("reset_button", SCRIPT)
    spec = importlib.util.spec_from_loader("reset_button", loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def put(path: str, text: str, mode: int = 0o644) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as file:
        file.write(text)
    os.chmod(path, mode)


def claim_entry(state: str, created: float, **more: object) -> dict:
    return {"hash": "h" * 64, "n": 5, "n2": 6, "created": created, "state": state, "source": "", **more}


@unittest.skipUnless(os.path.exists(SCRIPT), "the image's overlay is not beside this folder")
class GestureTest(unittest.TestCase):
    """The pure class: events and ticks in, actions out."""

    def setUp(self) -> None:
        self.rb = load()
        self.g = self.rb.Gesture()
        self.now = 100.0  # The monotonic clock of the events and ticks
        self.boot = 5000.0  # CLOCK_BOOTTIME seconds
        self.window: (float | None) = None
        self.reset: (dict | None) = None
        self.flag = False
        self.claims: list[dict] = []
        self.acts: list[tuple] = []
        self.see()

    def see(self) -> None:
        seen = self.rb.Seen(now=self.now, boot=self.boot, window=self.window, reset=self.reset, flag=self.flag,
                            claims=self.claims)
        self.acts += self.g.observe(seen)

    def advance(self, seconds: float) -> None:
        self.now += seconds
        self.boot += seconds
        self.see()
        self.acts += self.g.tick(self.now)

    def down(self) -> None:
        self.see()
        self.acts += self.g.event(EV_KEY, KEY, 1, self.now)

    def up(self) -> None:
        self.see()
        self.acts += self.g.event(EV_KEY, KEY, 0, self.now)

    def press(self, held: float = 0.2) -> None:
        self.down()
        self.advance(held)
        self.up()

    def burst(self, count: int, gap: float = 0.3) -> None:
        for i in range(count):
            if i:
                self.advance(gap)
            self.press()

    def kinds(self) -> list[str]:
        return [a[0] for a in self.acts if a[0] != "view" and a[0] != "log"]

    def confirms(self) -> list[int]:
        return [a[1] for a in self.acts if a[0] == "confirm"]

    def phase(self) -> str:
        return self.g.view()["phase"]

    def open_window(self) -> None:
        """The opening gesture, the reset's result and the window it writes."""
        self.burst(3)
        self.advance(3.0)
        self.reset = {"result": "ok", "step": "os-commit", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.advance(1.0)
        writes = [a for a in self.acts if a[0] == "write_window"]
        self.window = writes[-1][1]
        self.acts.clear()

    # The 10 s hold, the factory reset (unchanged)

    def test_a_hold_of_ten_seconds_runs_the_factory_reset(self) -> None:
        self.down()
        self.advance(9.9)
        self.assertEqual([], self.kinds())
        self.advance(0.1)
        self.assertEqual(["factory_reset"], self.kinds())

    def test_releasing_before_ten_seconds_cancels(self) -> None:
        self.down()
        self.advance(9.0)
        self.up()
        self.advance(30.0)
        self.assertEqual([], self.kinds())

    def test_the_hold_still_resets_while_a_web_reset_is_pending(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.assertEqual("resetting", self.phase())
        self.acts.clear()
        self.down()
        self.advance(10.0)
        self.assertEqual(["factory_reset"], self.kinds())

    # Presses and bursts

    def test_a_press_of_one_second_or_more_is_not_counted_and_ends_the_burst(self) -> None:
        self.open_window_for_confirms()
        self.press()
        self.press(0.2)
        self.assertEqual(2, self.g.view()["presses"])
        self.press(1.2)
        self.assertEqual(0, self.g.view()["presses"])
        self.assertEqual([2], self.confirms())  # the burst before it ended there, the long press is not a 3rd
        self.advance(5.0)
        self.assertEqual([2], self.confirms())

    def test_a_lone_long_press_does_nothing(self) -> None:
        self.open_window_for_confirms()
        self.press(1.5)
        self.advance(5.0)
        self.assertEqual([], self.confirms())

    def test_a_press_just_under_one_second_counts(self) -> None:
        self.open_window_for_confirms()
        self.press(0.9)
        self.advance(3.0)
        self.assertEqual([1], self.confirms())

    def test_presses_2_9_seconds_apart_are_one_burst(self) -> None:
        self.open_window_for_confirms()
        self.press()
        self.advance(2.9)
        self.press()
        self.advance(3.0)
        self.assertEqual([2], self.confirms())

    def test_presses_3_1_seconds_apart_are_two_bursts(self) -> None:
        self.open_window_for_confirms()
        self.press()
        self.advance(3.1)
        self.press()
        self.advance(3.0)
        self.assertEqual([1, 1], self.confirms())

    def test_a_burst_ends_three_seconds_after_its_last_release(self) -> None:
        self.open_window_for_confirms()
        self.burst(4)
        self.advance(2.9)
        self.assertEqual([], self.confirms())
        self.advance(0.1)
        self.assertEqual([4], self.confirms())

    def test_the_live_count_of_the_burst_in_progress(self) -> None:
        self.assertEqual(0, self.g.view()["presses"])
        self.press()
        self.press()
        self.assertEqual(2, self.g.view()["presses"])
        self.advance(3.0)
        self.assertEqual(0, self.g.view()["presses"])

    def open_window_for_confirms(self) -> None:
        self.open_window()
        self.advance(6.0)  # past the first 5 s

    # The gesture

    def test_three_presses_start_the_web_reset_and_delete_the_claims(self) -> None:
        self.burst(3)
        self.assertEqual([], self.kinds())
        self.advance(3.0)
        self.assertEqual(["start_reset", "delete_claims"], self.kinds())
        self.assertEqual("resetting", self.phase())

    def test_the_gesture_works_with_a_window_already_open(self) -> None:
        self.open_window_for_confirms()
        self.window = self.boot + 300
        self.burst(3)
        self.advance(3.0)
        self.assertEqual(["start_reset", "delete_claims"], self.kinds())
        self.assertEqual([], self.confirms())

    def test_the_window_opens_only_after_the_result_and_with_the_flag(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.acts.clear()
        before = int(self.boot)
        self.reset = {"result": "ok", "step": "os-commit", "started": before - 20, "at": before - 15}  # an old run
        self.flag = True
        self.advance(1.0)
        self.assertEqual([], self.kinds())
        self.reset = {"result": "running", "step": "start", "started": before, "at": before}
        self.advance(1.0)
        self.assertEqual([], self.kinds())
        self.assertEqual("resetting", self.phase())
        self.reset = {"result": "ok", "step": "os-commit", "started": before, "at": before + 8}
        self.advance(1.0)
        writes = [a for a in self.acts if a[0] == "write_window"]
        self.assertEqual(1, len(writes))
        self.assertEqual(self.boot + 600, writes[0][1])
        self.assertEqual("open", self.phase())
        self.acts.clear()
        self.advance(1.0)
        self.assertEqual([], self.kinds())  # once

    def test_a_failed_run_with_the_flag_is_a_result_too(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.acts.clear()
        self.reset = {"result": "failed", "step": "passwords", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.advance(1.0)
        self.assertEqual(["write_window"], self.kinds())

    def test_no_flag_after_the_run_opens_no_window_and_says_why(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.acts.clear()
        self.reset = {"result": "ok", "step": "os-commit", "started": int(self.boot), "at": int(self.boot)}
        self.flag = False
        self.advance(1.0)
        self.assertEqual([], self.kinds())
        self.assertTrue(any("web-setup" in a[1] for a in self.acts if a[0] == "log"))
        self.assertEqual("closed", self.phase())

    def test_it_gives_up_after_330_seconds(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.advance(329.0)
        self.assertEqual("resetting", self.phase())
        self.advance(2.0)
        self.assertEqual("closed", self.phase())
        self.reset = {"result": "ok", "step": "os-commit", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.acts.clear()
        self.advance(1.0)
        self.assertEqual([], self.kinds())  # a late result of a run nobody follows opens nothing

    def test_a_start_that_failed_stops_following(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.g.start_failed()
        self.assertEqual("closed", self.phase())

    def test_a_burst_during_the_reset_is_ignored(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.acts.clear()
        self.burst(5)
        self.advance(3.0)
        self.assertEqual([], self.kinds())

    # Confirm bursts

    def test_a_burst_of_five_in_a_window_confirms_five(self) -> None:
        self.open_window_for_confirms()
        self.burst(5)
        self.advance(3.0)
        self.assertEqual([5], self.confirms())

    def test_a_burst_of_one_confirms_one(self) -> None:
        self.open_window_for_confirms()
        self.press()
        self.advance(3.0)
        self.assertEqual([1], self.confirms())

    def test_no_window_means_no_confirm(self) -> None:
        self.burst(5)
        self.advance(3.0)
        self.assertEqual([], self.kinds())

    def test_a_window_past_its_deadline_is_no_window(self) -> None:
        self.open_window_for_confirms()
        self.window = self.boot - 1
        self.burst(5)
        self.advance(3.0)
        self.assertEqual([], self.confirms())

    def test_a_burst_that_starts_within_five_seconds_of_the_window_is_ignored(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.reset = {"result": "ok", "step": "os-commit", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.advance(1.0)
        self.window = [a for a in self.acts if a[0] == "write_window"][0][1]
        self.acts.clear()
        self.advance(4.0)
        self.burst(5)  # starts 4 s after the window opened
        self.advance(3.0)
        self.assertEqual([], self.confirms())
        self.advance(1.0)
        self.burst(5)  # starts later than 5 s
        self.advance(3.0)
        self.assertEqual([5], self.confirms())

    def test_a_burst_of_three_never_confirms(self) -> None:
        self.open_window_for_confirms()
        self.burst(3)
        self.advance(3.0)
        self.assertEqual([], self.confirms())

    def test_a_window_found_at_start_has_no_five_second_rule(self) -> None:
        self.window = self.boot + 300  # opened by an earlier run of the daemon
        self.see()
        self.burst(2)
        self.advance(3.0)
        self.assertEqual([2], self.confirms())

    # The view

    def test_the_view_in_each_phase(self) -> None:
        self.assertEqual({"phase": "closed", "until": None, "presses": 0, "asking": 0, "confirmed": False,
                          "last": None}, self.g.view())
        self.burst(3)
        self.advance(3.0)
        self.assertEqual({"phase": "resetting", "until": None, "presses": 0, "asking": 0, "confirmed": False,
                          "last": None}, self.g.view())
        self.reset = {"result": "ok", "step": "os-commit", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.advance(1.0)
        until = self.boot + 600.0
        self.assertEqual({"phase": "open", "until": until, "presses": 0, "asking": 0, "confirmed": False,
                          "last": None}, self.g.view())
        self.window = until
        self.advance(1.0)
        self.assertEqual("open", self.phase())
        self.window = None  # a set password deletes it
        self.advance(1.0)
        self.assertEqual("closed", self.phase())

    def test_the_window_ends_with_its_deadline(self) -> None:
        self.open_window_for_confirms()
        self.window = self.boot + 5
        self.advance(1.0)
        self.assertEqual("open", self.phase())
        self.advance(5.0)
        self.assertEqual("closed", self.phase())

    def test_asking_and_confirmed_follow_the_claims(self) -> None:
        self.open_window_for_confirms()
        self.window = self.boot + 300
        self.claims = [claim_entry("pending", self.boot - 10), claim_entry("second", self.boot - 20),
                       claim_entry("refused", self.boot - 5, reason="count"),
                       claim_entry("pending", self.boot - 130)]  # expired
        self.advance(0.0)
        self.assertEqual((2, False), (self.g.view()["asking"], self.g.view()["confirmed"]))
        self.claims = [claim_entry("confirmed", self.boot - 50, confirmed_at=self.boot - 10)]
        self.advance(0.0)
        self.assertEqual((0, True), (self.g.view()["asking"], self.g.view()["confirmed"]))
        self.advance(115.0)  # the confirmed claim is good for 120 s
        self.assertEqual((0, False), (self.g.view()["asking"], self.g.view()["confirmed"]))

    def test_the_claims_do_not_show_while_closed(self) -> None:
        self.claims = [claim_entry("pending", self.boot - 10)]
        self.advance(0.0)
        self.assertEqual(0, self.g.view()["asking"])

    def test_last_is_the_last_confirm(self) -> None:
        self.open_window_for_confirms()
        self.g.confirmed("refused", "count")
        self.assertEqual({"result": "refused", "reason": "count", "at": int(self.boot)}, self.g.view()["last"])
        self.g.confirmed("second", "")
        self.assertEqual({"result": "second", "reason": "", "at": int(self.boot)}, self.g.view()["last"])

    def test_the_view_is_sent_when_it_changes_and_at_most_once_a_second(self) -> None:
        views = lambda: [a[1] for a in self.acts if a[0] == "view"]  # noqa: E731
        self.advance(0.0)
        self.assertEqual(1, len(views()))  # the first look
        self.advance(0.3)
        self.assertEqual(1, len(views()))  # nothing changed
        self.press()  # 1 press: a change, but too soon
        self.assertEqual(1, len(views()))
        self.assertAlmostEqual(0.5, self.g.next_wait(self.now), places=1)  # when it may go out
        self.advance(1.0)
        self.assertEqual(2, len(views()))
        self.assertEqual(1, views()[-1]["presses"])
        for _ in range(5):
            self.advance(0.1)
        self.assertEqual(2, len(views()))

    def test_it_waits_for_the_next_thing_and_never_longer(self) -> None:
        self.advance(0.0)
        self.assertIsNone(self.g.next_wait(self.now))  # idle: the view went out, nothing to follow
        self.down()
        self.assertAlmostEqual(1.0, self.g.next_wait(self.now), places=2)  # the end of a short press
        self.advance(1.0)
        self.assertAlmostEqual(9.0, self.g.next_wait(self.now), places=2)
        self.up()
        self.advance(0.0)
        self.assertIsNone(self.g.next_wait(self.now))
        self.burst(1)
        self.assertLessEqual(self.g.next_wait(self.now), 3.0)

    def test_events_of_other_keys_and_repeats_are_ignored(self) -> None:
        self.see()
        self.assertEqual([], self.g.event(0, 0, 0, self.now))
        self.assertEqual([], self.g.event(EV_KEY, 30, 1, self.now))
        self.down()
        self.assertEqual([], self.g.event(EV_KEY, KEY, 2, self.now + 0.1))  # autorepeat
        self.assertEqual([], self.g.event(EV_KEY, KEY, 1, self.now + 0.1))  # a second press without release
        self.advance(0.2)
        self.up()
        self.assertEqual(1, self.g.view()["presses"])


@unittest.skipUnless(os.path.exists(SCRIPT), "the image's overlay is not beside this folder")
class ShellTest(unittest.TestCase):
    """The I/O around the class, in a scratch tree, with commands that only write down what they were asked."""

    def setUp(self) -> None:
        self.rb = load()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.run_dir = f"{self.tmp}/run/rm10"
        self.bin = f"{self.tmp}/bin"
        self.trace = f"{self.tmp}/trace"
        os.makedirs(self.run_dir)
        put(f"{self.bin}/systemctl", '#!/bin/sh\necho "systemctl $*" >> "$TRACE"\n', 0o755)
        put(f"{self.bin}/factory-reset", '#!/bin/sh\necho "factory-reset" >> "$TRACE"\n', 0o755)
        put(f"{self.bin}/auth-apply", '#!/bin/sh\necho "auth-apply $*" >> "$TRACE"\ncat "$ANSWER"\n', 0o755)
        put(f"{self.tmp}/answer", '{"result": "none"}\n')
        env = mock.patch.dict(os.environ, {"TRACE": self.trace, "ANSWER": f"{self.tmp}/answer"})
        env.start()
        self.addCleanup(env.stop)
        self.now = 100.0
        self.boot = 5000.0
        self.make_shell()

    def make_shell(self) -> None:
        paths = self.rb.Paths(self.tmp)
        paths.systemctl = f"{self.bin}/systemctl"
        paths.factory_reset = f"{self.bin}/factory-reset"
        paths.auth_apply = f"{self.bin}/auth-apply"
        self.shell = self.rb.Shell(paths, self.rb.Gesture(), boot_clock=lambda: self.boot)
        self.out = io.StringIO()

    def cycle(self, *events: tuple, advance: float = 0.0) -> None:
        self.now += advance
        self.boot += advance
        with contextlib.redirect_stdout(self.out):
            self.shell.cycle(list(events), self.now)

    def press(self, held: float = 0.2) -> None:
        self.cycle((EV_KEY, KEY, 1, self.now))
        self.cycle(advance=held)
        self.cycle((EV_KEY, KEY, 0, self.now))

    def burst(self, count: int) -> None:
        for i in range(count):
            if i:
                self.cycle(advance=0.3)
            self.press()

    def trace_lines(self) -> list[str]:
        try:
            with open(self.trace) as file:
                return file.read().splitlines()
        except FileNotFoundError:
            return []

    def view(self) -> dict:
        with open(f"{self.run_dir}/button-recovery.json") as file:
            return json.load(file)

    def web_reset_record(self, result: str, started: (int | None) = None) -> None:
        started = int(self.boot) if started is None else started
        put(f"{self.run_dir}/web-reset.json",
            json.dumps({"result": result, "step": "os-commit", "started": started, "at": int(self.boot)}))

    def gesture(self) -> None:
        self.burst(3)
        self.cycle(advance=3.0)

    def open_window(self, flag: bool = True) -> None:
        put(f"{self.run_dir}/presence/claims.json", '{"claims": []}', 0o600)
        self.gesture()
        self.web_reset_record("ok")
        if flag:
            put(f"{self.run_dir}/web-setup", "")
        self.cycle(advance=1.0)

    def test_the_gesture_starts_the_unit_without_blocking_and_deletes_the_claims(self) -> None:
        put(f"{self.run_dir}/presence/claims.json", '{"claims": []}', 0o600)
        self.gesture()
        self.assertEqual(["systemctl --no-block start rm10-web-reset.service"], self.trace_lines())
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence/claims.json"))
        self.assertEqual("resetting", self.view()["phase"])
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence.json"))

    def test_the_window_is_written_after_the_result_atomically(self) -> None:
        self.open_window()
        path = f"{self.run_dir}/presence.json"
        with open(path) as file:
            self.assertEqual({"until": self.boot + 600}, json.load(file))
        info = os.lstat(path)
        self.assertEqual(0o644, stat.S_IMODE(info.st_mode))
        self.assertEqual(os.geteuid(), info.st_uid)
        self.assertEqual(["button-recovery.json", "presence", "presence.json", "web-reset.json", "web-setup"],
                         sorted(os.listdir(self.run_dir)))  # no temporary file left behind
        self.cycle(advance=2.0)
        self.assertEqual("open", self.view()["phase"])

    def test_without_the_flag_no_window_is_written_and_the_log_says_why(self) -> None:
        self.open_window(flag=False)
        self.cycle(advance=2.0)
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence.json"))
        self.assertIn("web-setup", self.out.getvalue())
        self.assertEqual("closed", self.view()["phase"])

    def test_a_stale_result_is_not_this_runs(self) -> None:
        self.gesture()
        put(f"{self.run_dir}/web-setup", "")
        self.web_reset_record("ok", started=int(self.boot) - 100)
        self.cycle(advance=1.0)
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence.json"))

    def test_the_view_file_is_public_json_and_written_atomically(self) -> None:
        self.cycle()
        path = f"{self.run_dir}/button-recovery.json"
        self.assertEqual(0o644, stat.S_IMODE(os.lstat(path).st_mode))
        self.assertEqual({"phase": "closed", "until": None, "presses": 0, "asking": 0, "confirmed": False,
                          "last": None}, self.view())
        self.assertEqual(["button-recovery.json"], os.listdir(self.run_dir))

    def test_the_view_is_written_at_most_once_a_second(self) -> None:
        self.cycle()
        writes = self.shell.view_writes
        for _ in range(5):
            self.press(0.1)  # a change at each press
        self.assertLessEqual(self.shell.view_writes - writes, 2)

    def test_a_window_that_is_a_link_or_open_to_others_is_no_window(self) -> None:
        put(f"{self.tmp}/real.json", json.dumps({"until": self.boot + 300}))
        os.symlink(f"{self.tmp}/real.json", f"{self.run_dir}/presence.json")
        self.cycle()
        self.assertEqual("closed", self.view()["phase"])
        os.unlink(f"{self.run_dir}/presence.json")
        put(f"{self.run_dir}/presence.json", json.dumps({"until": self.boot + 300}), 0o666)
        self.cycle(advance=2.0)
        self.assertEqual("closed", self.view()["phase"])
        os.chmod(f"{self.run_dir}/presence.json", 0o644)
        self.cycle(advance=2.0)
        self.assertEqual("open", self.view()["phase"])
        os.unlink(f"{self.run_dir}/presence.json")  # a set password deletes it
        self.cycle(advance=2.0)
        self.assertEqual("closed", self.view()["phase"])

    def test_a_burst_in_a_window_runs_claim_confirm_directly_and_logs_no_token(self) -> None:
        self.open_window()
        self.cycle(advance=6.0)
        put(f"{self.tmp}/answer", '{"result": "second"}\n')
        self.burst(5)
        self.cycle(advance=3.0)
        self.assertEqual(["systemctl --no-block start rm10-web-reset.service", "auth-apply claim-confirm 5"],
                         self.trace_lines())
        self.assertIn("second", self.out.getvalue())
        self.cycle(advance=2.0)
        self.assertEqual("second", self.view()["last"]["result"])

    def test_no_window_no_confirm(self) -> None:
        self.burst(5)
        self.cycle(advance=3.0)
        self.assertEqual([], self.trace_lines())

    def test_the_hold_runs_the_factory_reset_while_waiting_for_the_web_reset(self) -> None:
        self.gesture()
        self.cycle((EV_KEY, KEY, 1, self.now))
        self.cycle(advance=10.0)
        self.assertEqual("factory-reset", self.trace_lines()[-1])

    def test_claims_are_read_again_only_when_the_file_changes(self) -> None:
        put(f"{self.run_dir}/presence.json", json.dumps({"until": self.boot + 600}))
        put(f"{self.run_dir}/presence/lock", "", 0o600)
        claims = f"{self.run_dir}/presence/claims.json"
        put(claims, json.dumps({"claims": [claim_entry("pending", self.boot)]}), 0o600)
        self.cycle()
        self.cycle(advance=1.0)
        self.assertEqual(1, self.view()["asking"])
        reads = self.shell.claim_reads
        for _ in range(4):
            self.cycle(advance=1.0)
        self.assertEqual(reads, self.shell.claim_reads)
        put(claims, json.dumps({"claims": [claim_entry("pending", self.boot), claim_entry("second", self.boot)]}),
            0o600)
        os.utime(claims, ns=(1, 1))
        self.cycle(advance=1.0)
        self.assertEqual(reads + 1, self.shell.claim_reads)
        self.cycle(advance=1.0)
        self.assertEqual(2, self.view()["asking"])

    def test_a_damaged_claims_file_is_no_claims(self) -> None:
        put(f"{self.run_dir}/presence.json", json.dumps({"until": self.boot + 600}))
        for text in ("not json", '{"claims": 3}', '{"claims": [1, {"state": 7}]}', "[]", ""):
            put(f"{self.run_dir}/presence/claims.json", text, 0o600)
            os.utime(f"{self.run_dir}/presence/claims.json", ns=(len(text) + 1, len(text) + 1))
            self.cycle(advance=1.0)
            self.cycle(advance=1.0)
            self.assertEqual(0, self.view()["asking"], text)

    def test_a_command_that_cannot_run_does_not_end_the_daemon(self) -> None:
        paths = self.shell.paths
        paths.systemctl = f"{self.tmp}/missing"
        paths.auth_apply = f"{self.tmp}/missing"
        paths.factory_reset = f"{self.tmp}/missing"
        self.gesture()
        self.cycle(advance=2.0)
        self.assertEqual("closed", self.view()["phase"])  # the start failed: nothing to follow
        put(f"{self.run_dir}/presence.json", json.dumps({"until": self.boot + 600}))
        self.cycle(advance=1.0)
        self.burst(2)
        self.cycle(advance=3.0)
        self.cycle((EV_KEY, KEY, 1, self.now))
        self.cycle(advance=10.0)  # the factory reset cannot run either

    def test_an_error_in_a_cycle_is_logged_and_the_loop_goes_on(self) -> None:
        with mock.patch.object(self.shell, "observe", side_effect=RuntimeError("boom")):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.shell.cycle_safely([], self.now)
        self.assertIn("boom", err.getvalue())

    def test_the_event_clock_is_set_to_monotonic(self) -> None:
        self.assertEqual(0x400445A0, self.rb.EVIOCSCLOCKID)
        with mock.patch.object(self.rb.fcntl, "ioctl") as ioctl:
            self.assertTrue(self.rb.set_event_clock(7))
        ioctl.assert_called_once()
        (fd, request, arg) = ioctl.call_args.args
        self.assertEqual((7, 0x400445A0), (fd, request))
        self.assertEqual(self.rb.struct.pack("i", self.rb.time.CLOCK_MONOTONIC), arg)
        with mock.patch.object(self.rb.fcntl, "ioctl", side_effect=OSError):
            self.assertFalse(self.rb.set_event_clock(7))

    def test_the_production_paths_are_the_images_and_the_unit_sets_no_override(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=False):
            for name in [n for n in os.environ if n.startswith("RESET_BUTTON_")]:
                del os.environ[name]
            paths = self.rb.Paths.from_env()
        self.assertEqual("/run/rm10/presence.json", paths.presence)
        self.assertEqual("/run/rm10/presence/claims.json", paths.claims)
        self.assertEqual("/run/rm10/button-recovery.json", paths.view)
        self.assertEqual("/usr/libexec/rm10-extras/auth-apply", paths.auth_apply)
        self.assertEqual("/usr/libexec/rm10/factory-reset", paths.factory_reset)
        with open(UNIT) as file:
            text = file.read()
        self.assertNotIn("RESET_BUTTON", text)
        self.assertIn("Description=", text)


@unittest.skipUnless(os.path.exists(SCRIPT), "the image's overlay is not beside this folder")
class AuthApplyEndToEndTest(unittest.TestCase):
    """The daemon's logic against the image's own auth-apply: claim, then two bursts, as the owner does it."""

    def setUp(self) -> None:
        self.rb = load()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.run_dir = f"{self.tmp}/run/rm10"
        os.makedirs(self.run_dir)
        put(f"{self.tmp}/bin/shim.py", SHIM)
        put(f"{self.tmp}/bin/auth-apply", '#!/bin/sh\nexec python3 -I "$SHIM_PY" "$@"\n', 0o755)
        put(f"{self.tmp}/bin/systemctl", "#!/bin/sh\nexit 0\n", 0o755)
        env = mock.patch.dict(os.environ, {"SHIM_HELPERS": HELPERS, "SHIM_RUN": self.run_dir,
                                           "SHIM_PY": f"{self.tmp}/bin/shim.py", "PYTHONDONTWRITEBYTECODE": "1"})
        env.start()
        self.addCleanup(env.stop)
        paths = self.rb.Paths(self.tmp)
        paths.systemctl = f"{self.tmp}/bin/systemctl"
        paths.auth_apply = f"{self.tmp}/bin/auth-apply"
        self.shell = self.rb.Shell(paths, self.rb.Gesture())  # the real boot clock, as auth-apply reads it
        self.now = 100.0
        self.out = io.StringIO()

    def cycle(self, *events: tuple, advance: float = 0.0) -> None:
        self.now += advance
        with contextlib.redirect_stdout(self.out):
            self.shell.cycle(list(events), self.now)

    def burst(self, count: int) -> None:
        for i in range(count):
            if i:
                self.cycle(advance=0.3)
            self.cycle((EV_KEY, KEY, 1, self.now))
            self.cycle(advance=0.2)
            self.cycle((EV_KEY, KEY, 0, self.now))
        self.cycle(advance=3.0)

    def auth(self, *argv: str, stdin: str = "") -> dict:
        import subprocess
        res = subprocess.run([f"{self.tmp}/bin/auth-apply", *argv], input=stdin, capture_output=True, text=True,
                             check=True)
        return json.loads(res.stdout)

    def view(self) -> dict:
        with open(f"{self.run_dir}/button-recovery.json") as file:
            return json.load(file)

    def test_claim_then_two_bursts_confirm_it(self) -> None:
        # The opening gesture; the reset's result is written as the unit would (started: this boot second)
        self.burst(3)
        up = int(self.shell.boot_clock())
        put(f"{self.run_dir}/web-reset.json", json.dumps({"result": "ok", "step": "os-commit", "started": up, "at": up}))
        put(f"{self.run_dir}/web-setup", "")
        self.cycle(advance=1.0)
        self.cycle(advance=6.0)
        self.assertEqual("open", self.view()["phase"])
        got = self.auth("claim", stdin="192.0.2.1\n")
        self.cycle(advance=2.0)
        self.assertEqual(1, self.view()["asking"])
        self.burst(got["n"])
        self.cycle(advance=2.0)
        state = self.auth("claim-state", stdin=got["token"] + "\n")
        self.assertEqual("second", state["state"])
        self.assertEqual("second", self.view()["last"]["result"])
        self.burst(state["n2"])
        self.cycle(advance=2.0)
        self.assertEqual("confirmed", self.auth("claim-state", stdin=got["token"] + "\n")["state"])
        self.assertEqual({"result": "confirmed", "reason": ""}, {k: self.view()["last"][k] for k in ("result", "reason")})
        self.assertTrue(self.view()["confirmed"])
        self.assertEqual(0, self.view()["asking"])
        self.assertNotIn(got["token"], self.out.getvalue())

    def test_two_claims_are_refused_with_the_reason(self) -> None:
        self.burst(3)
        up = int(self.shell.boot_clock())
        put(f"{self.run_dir}/web-reset.json", json.dumps({"result": "ok", "step": "os-commit", "started": up, "at": up}))
        put(f"{self.run_dir}/web-setup", "")
        self.cycle(advance=1.0)
        self.cycle(advance=6.0)
        first = self.auth("claim", stdin="192.0.2.1\n")
        self.auth("claim", stdin="192.0.2.2\n")
        self.burst(first["n"])
        self.cycle(advance=2.0)
        self.assertEqual({"result": "refused", "reason": "two"},
                         {k: self.view()["last"][k] for k in ("result", "reason")})


if __name__ == "__main__":
    unittest.main()
