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
        self.has_password = False
        self.write_ok = True
        self.claims: list[dict] = []
        self.approval = False
        self.acts: list[tuple] = []
        self.see()

    def see(self) -> None:
        seen = self.rb.Seen(now=self.now, boot=self.boot, window=self.window, reset=self.reset, flag=self.flag,
                            has_password=self.has_password, claims=self.claims, approval=self.approval)
        self.take(self.g.observe(seen))

    def take(self, actions: list[tuple]) -> None:
        for action in actions:
            if action[0] == "view":
                self.g.view_written(action[1])  # the shell's report that the file was written
            elif action[0] == "write_window":
                (self.g.window_written if self.write_ok else lambda _u: self.g.window_failed())(action[1])
        self.acts += actions

    def advance(self, seconds: float) -> None:
        self.now += seconds
        self.boot += seconds
        self.see()
        self.take(self.g.tick(self.now))

    def down(self) -> None:
        self.see()
        self.take(self.g.event(EV_KEY, KEY, 1, self.now))

    def up(self) -> None:
        self.see()
        self.take(self.g.event(EV_KEY, KEY, 0, self.now))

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

    # An install asked on the web that waits for presses

    def test_a_burst_goes_to_the_approval_even_one_of_three(self) -> None:
        for count in (3, 6):
            self.acts.clear()
            self.approval = True
            self.burst(count)
            self.advance(3.0)
            self.assertEqual([("press", count)], [a for a in self.acts if a[0] == "press"])
            self.assertEqual(["press"], self.kinds())

    def test_the_rest_of_a_broken_burst_is_not_the_gesture_but_a_later_one_is(self) -> None:
        self.approval = True
        self.burst(2)
        self.advance(3.0)
        self.approval = False  # Miscounted: the request ended
        self.acts.clear()
        self.burst(3)
        self.advance(3.0)
        self.assertEqual([], self.kinds())
        self.advance(20.0)
        self.burst(3)
        self.advance(3.0)
        self.assertNotEqual([], self.kinds())

    def test_the_hold_still_resets_while_an_approval_waits(self) -> None:
        self.approval = True
        self.down()
        self.advance(10.0)
        self.assertEqual(["factory_reset"], self.kinds())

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
        self.assertEqual(["close_window", "start_reset", "delete_claims"], self.kinds())
        self.assertEqual("resetting", self.phase())

    def test_the_gesture_works_with_a_window_already_open(self) -> None:
        self.open_window_for_confirms()
        self.window = self.boot + 300
        self.burst(3)
        self.advance(3.0)
        self.assertEqual(["close_window", "start_reset", "delete_claims"], self.kinds())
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
        self.assertEqual(int(self.boot) + 600, writes[0][1])
        self.assertIs(int, type(writes[0][1]))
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
        for count in (1, 2, 4, 6):
            self.burst(count)
            self.advance(3.0)
            self.assertEqual([], self.kinds())

    # Bridge off

    def test_five_presses_turn_the_bridge_off(self) -> None:
        self.burst(5)
        self.assertEqual([], self.kinds())  # A 6th may follow
        self.advance(3.0)
        self.assertEqual(["bridge_off"], self.kinds())

    def test_five_presses_for_a_window_or_an_approval_leave_the_bridge(self) -> None:
        self.approval = True
        self.burst(5)
        self.advance(3.0)
        self.approval = False
        self.burst(5)  # The rest of a burst that broke in two
        self.advance(3.0)
        self.assertEqual(["press"], self.kinds())
        self.advance(20.0)
        self.open_window_for_confirms()
        self.burst(5)
        self.advance(3.0)
        self.assertEqual(["confirm"], self.kinds())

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

    def test_a_window_found_at_start_counts_from_when_it_was_found(self) -> None:
        self.window = self.boot + 300  # opened by an earlier run of the daemon, or lost for a look
        self.see()
        self.burst(2)
        self.advance(3.0)
        self.assertEqual([], self.confirms())
        self.advance(3.0)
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
        until = int(self.boot) + 600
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


    def test_the_window_and_the_view_say_whole_seconds(self) -> None:
        self.boot = 5000.37
        self.burst(3)
        self.advance(3.0)
        self.reset = {"result": "ok", "step": "os-commit", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.advance(1.0)
        writes = [a for a in self.acts if a[0] == "write_window"]
        self.assertIs(int, type(writes[0][1]))
        self.assertIs(int, type(self.g.view()["until"]))
        self.window = self.boot + 300.5  # a file with a fraction
        self.advance(1.0)
        self.assertIs(int, type(self.g.view()["until"]))

    def test_a_hold_while_a_window_is_open_still_resets(self) -> None:
        self.open_window_for_confirms()
        self.down()
        self.advance(10.0)
        self.assertEqual(["factory_reset"], self.kinds())

    def test_a_hold_right_after_three_short_presses_starts_the_web_reset_then_resets(self) -> None:
        self.burst(3)
        self.advance(0.5)
        self.down()
        self.advance(1.0)
        self.assertEqual(["close_window", "start_reset", "delete_claims"], self.kinds())
        self.advance(9.0)
        self.assertEqual(["close_window", "start_reset", "delete_claims", "factory_reset"], self.kinds())

    def test_dropped_events_are_not_trusted_and_the_key_is_read_again(self) -> None:
        self.down()
        self.assertEqual([("log", "input events were dropped: the key state is read again")],
                         self.g.event(0, 3, 0, self.now))
        self.assertEqual([], self.g.event(EV_KEY, KEY, 0, self.now + 0.2))  # dropped with the rest
        self.assertEqual([("sync_key",)], self.g.event(0, 0, 0, self.now + 0.2))
        self.g.key_state(False, self.now + 0.2)  # the release was lost: the key is up
        self.advance(30.0)
        self.assertEqual([], self.kinds())
        self.assertEqual(0, self.g.view()["presses"])

    def test_a_key_still_down_after_dropped_events_keeps_counting_the_hold(self) -> None:
        self.g.event(0, 3, 0, self.now)
        self.g.event(0, 0, 0, self.now)
        self.g.key_state(True, self.now)
        self.advance(10.0)
        self.assertEqual(["factory_reset"], self.kinds())

    def test_a_view_that_could_not_be_written_is_tried_again_not_in_a_loop(self) -> None:
        self.assertEqual(1, len(self.g.tick(self.now)))  # never reported as written
        self.now += 0.5
        self.assertEqual([], self.g.tick(self.now))
        self.assertAlmostEqual(0.5, self.g.next_wait(self.now), places=2)
        self.now += 0.5
        self.assertEqual(1, len(self.g.tick(self.now)))

    def test_a_failed_run_with_a_password_opens_no_window(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.acts.clear()
        self.reset = {"result": "failed", "step": "passwords", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.has_password = True
        self.advance(1.0)
        self.assertEqual([], self.kinds())
        self.assertTrue(any("password" in a[1] for a in self.acts if a[0] == "log"))
        self.assertTrue(self.g.wants_password_check(self.reset) is False)  # no longer following

    def test_a_run_that_was_already_going_is_joined(self) -> None:
        self.burst(3)
        self.advance(3.0)
        began = int(self.boot)
        self.acts.clear()
        self.flag = True
        self.reset = {"result": "running", "step": "restart-kvmd", "started": began - 30, "at": began - 5}
        self.advance(1.0)
        self.reset = {"result": "ok", "step": "os-commit", "started": began - 30, "at": began + 2}
        self.advance(1.0)
        self.assertEqual([], self.kinds())  # it ended, but 5 s have not passed without a record of our own
        self.advance(4.0)
        self.assertEqual(["write_window"], self.kinds())

    def test_the_end_of_a_run_that_was_not_seen_running_is_not_joined(self) -> None:
        self.burst(3)
        self.advance(3.0)
        began = int(self.boot)
        self.acts.clear()
        self.flag = True
        self.reset = {"result": "ok", "step": "os-commit", "started": began - 30, "at": began + 2}
        self.advance(10.0)
        self.assertEqual([], self.kinds())

    def test_the_end_of_a_run_before_the_gesture_is_not_joined(self) -> None:
        self.burst(3)
        self.advance(3.0)
        began = int(self.boot)
        self.acts.clear()
        self.flag = True
        self.reset = {"result": "running", "step": "start", "started": began - 30, "at": began - 30}
        self.advance(1.0)
        self.reset = {"result": "ok", "step": "os-commit", "started": began - 30, "at": began - 1}
        self.advance(10.0)
        self.assertEqual([], self.kinds())


    def test_a_joined_run_that_failed_is_checked_for_a_password_too(self) -> None:
        self.burst(3)
        self.advance(3.0)
        began = int(self.boot)
        self.flag = True
        self.reset = {"result": "running", "step": "restart-kvmd", "started": began - 30, "at": began - 5}
        self.advance(1.0)
        self.reset = {"result": "failed", "step": "passwords", "started": began - 30, "at": began + 2}
        self.advance(1.0)
        self.assertFalse(self.g.wants_password_check(self.reset))  # not yet: 5 s have not passed
        self.g.refresh(self.now, began + 5.0)  # still following, 5 s after the gesture
        self.assertTrue(self.g.wants_password_check(self.reset))  # the shell asks `auth-apply has` for a joined run too
        self.has_password = True
        self.acts.clear()
        self.advance(4.0)
        self.assertEqual([], self.kinds())
        self.assertEqual("closed", self.phase())

    def test_a_run_of_our_own_seen_stops_the_joining(self) -> None:
        self.burst(3)
        self.advance(3.0)
        began = int(self.boot)
        self.acts.clear()
        self.flag = True
        self.reset = {"result": "running", "step": "start", "started": began - 30, "at": began - 5}
        self.advance(1.0)
        self.reset = {"result": "running", "step": "start", "started": began, "at": began}  # ours began
        self.advance(1.0)
        self.reset = {"result": "ok", "step": "os-commit", "started": began - 30, "at": began + 2}
        self.advance(10.0)
        self.assertEqual([], self.kinds())  # that end is not ours, and ours is still running

    def test_the_window_exists_only_after_it_was_written(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.reset = {"result": "ok", "step": "os-commit", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.write_ok = False
        self.advance(1.0)
        self.assertIn("write_window", self.kinds())
        self.assertEqual("closed", self.phase())
        self.write_ok = True
        self.reset = None
        self.advance(1.0)
        self.assertEqual("closed", self.phase())

    def test_a_written_window_opens_the_phase(self) -> None:
        self.burst(3)
        self.advance(3.0)
        self.reset = {"result": "ok", "step": "os-commit", "started": int(self.boot), "at": int(self.boot)}
        self.flag = True
        self.advance(1.0)
        self.assertEqual("open", self.phase())

    def test_no_hold_fires_while_events_are_dropped(self) -> None:
        self.down()
        self.g.event(0, 3, 0, self.now)
        self.advance(10.0)
        self.assertEqual([], self.kinds())
        self.take(self.g.event(0, 0, 0, self.now))
        self.g.key_state(True, self.now)  # still down
        self.advance(10.0)
        self.assertEqual(["sync_key", "factory_reset"], self.kinds())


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
        put(f"{self.bin}/auth-apply",
            '#!/bin/sh\necho "auth-apply $*" >> "$TRACE"\n[ "$1" = has ] && { echo "${HAS_OUT-}"; exit "${HAS_EXIT:-0}"; }\ncat "$ANSWER"\n', 0o755)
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
            doc = json.load(file)
        self.assertEqual({"until": int(self.boot) + 600}, doc)
        self.assertIs(int, type(doc["until"]))
        with open(path) as file:
            self.assertNotIn(".", file.read())  # no fraction in the file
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
        self.burst(4)
        self.cycle(advance=3.0)
        self.assertEqual([], self.trace_lines())

    def test_five_presses_run_net_apply_once(self) -> None:
        put(f"{self.bin}/net-apply", f'#!/bin/sh\necho "net-apply $*" >> "{self.trace}"\n', 0o755)
        self.shell.paths.net_apply = f"{self.bin}/net-apply"
        self.burst(5)
        self.cycle(advance=3.0)
        self.cycle(advance=5.0)
        self.assertEqual(["net-apply share off"], self.trace_lines())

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
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.gesture()
            self.cycle(advance=2.0)
            self.assertEqual("closed", self.view()["phase"])  # the start failed: nothing to follow
            put(f"{self.run_dir}/presence.json", json.dumps({"until": self.boot + 600}))
            self.cycle(advance=2.0)
            self.assertEqual("open", self.view()["phase"])
            self.cycle(advance=10.0)
            self.burst(2)
            self.cycle(advance=3.0)
            self.cycle((EV_KEY, KEY, 1, self.now))
            self.cycle(advance=10.0)  # the factory reset cannot run either
            self.cycle(advance=2.0)  # and the loop still answers: a new burst is counted
            self.assertEqual(0, self.shell.gesture.count)
            self.press()
            self.assertEqual(1, self.shell.gesture.count)
        for name in ("start_reset", "confirm", "factory_reset"):
            self.assertIn(f"{name} failed", err.getvalue())

    def test_an_error_in_a_cycle_is_logged_and_the_events_are_not_lost(self) -> None:
        with mock.patch.object(self.shell, "observe", side_effect=RuntimeError("boom")):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.shell.cycle_safely([(EV_KEY, KEY, 1, self.now), (EV_KEY, KEY, 0, self.now + 0.2)], self.now + 0.2)
        self.assertIn("boom", err.getvalue())
        self.assertEqual(1, self.shell.gesture.count)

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
        self.assertEqual("/usr/libexec/rm10-extras/net-apply", paths.net_apply)
        self.assertTrue(os.path.exists(os.path.join(HELPERS, "net-apply")))
        with open(UNIT) as file:
            text = file.read()
        self.assertNotIn("RESET_BUTTON", text)
        self.assertIn("Description=", text)


    def test_the_gesture_closes_the_old_window_and_the_claims(self) -> None:
        put(f"{self.run_dir}/presence.json", json.dumps({"until": self.boot + 500}))
        put(f"{self.run_dir}/presence/claims.json", '{"claims": []}', 0o600)
        self.cycle()
        self.assertEqual("open", self.view()["phase"])
        self.gesture()
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence.json"))
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence/claims.json"))

    def test_a_claim_made_while_the_reset_ran_is_gone_when_the_window_opens(self) -> None:
        self.gesture()
        put(f"{self.run_dir}/presence/claims.json", '{"claims": [1]}', 0o600)
        self.web_reset_record("ok")
        put(f"{self.run_dir}/web-setup", "")
        self.cycle(advance=1.0)
        self.assertTrue(os.path.exists(f"{self.run_dir}/presence.json"))
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence/claims.json"))

    def test_nothing_is_deleted_while_someone_else_holds_the_claims_lock(self) -> None:
        put(f"{self.run_dir}/presence/lock", "", 0o600)
        put(f"{self.run_dir}/presence/claims.json", '{"claims": []}', 0o600)
        self.shell.lock_wait = 0.1
        other = os.open(f"{self.run_dir}/presence/lock", os.O_RDWR)
        self.addCleanup(os.close, other)
        self.rb.fcntl.flock(other, self.rb.fcntl.LOCK_EX)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.gesture()
            self.web_reset_record("ok")
            put(f"{self.run_dir}/web-setup", "")
            self.cycle(advance=1.0)
        self.assertTrue(os.path.exists(f"{self.run_dir}/presence/claims.json"))  # never unlinked without the lock
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence.json"))  # and no window over old claims
        self.assertIn("locked", err.getvalue())
        self.cycle(advance=2.0)
        self.assertEqual("closed", self.view()["phase"])  # the state does not say open
        self.assertIsNone(self.shell.gesture.until)
        self.assertIn("no window", self.out.getvalue())

    def test_a_failed_run_opens_the_window_only_when_the_web_has_no_password(self) -> None:
        # Exit 1 alone is not enough: Python exits 1 on a crash too, and only "none" says there is no password
        for (exit_code, out, window) in ((0, "set", False), (1, "", False), (1, "none", True)):
            with self.subTest(exit_code=exit_code, out=out), \
                    mock.patch.dict(os.environ, {"HAS_EXIT": str(exit_code), "HAS_OUT": out}):
                self.make_shell()
                self.now += 10
                for name in ("presence.json", "web-reset.json"):
                    if os.path.exists(f"{self.run_dir}/{name}"):
                        os.unlink(f"{self.run_dir}/{name}")
                self.gesture()
                put(f"{self.run_dir}/web-reset.json", json.dumps({"result": "failed", "step": "passwords",
                                                                  "started": int(self.boot), "at": int(self.boot)}))
                put(f"{self.run_dir}/web-setup", "")
                self.cycle(advance=1.0)
                self.assertEqual(window, os.path.exists(f"{self.run_dir}/presence.json"))
                self.assertIn("auth-apply has", self.trace_lines())

    def test_a_joined_run_that_failed_asks_for_the_password_too(self) -> None:
        put(f"{self.run_dir}/web-setup", "")
        self.gesture()
        began = int(self.boot)
        put(f"{self.run_dir}/web-reset.json", json.dumps({"result": "running", "step": "restart-kvmd",
                                                          "started": began - 30, "at": began - 5}))
        self.cycle(advance=1.0)
        put(f"{self.run_dir}/web-reset.json", json.dumps({"result": "failed", "step": "passwords",
                                                          "started": began - 30, "at": began + 1}))
        with mock.patch.dict(os.environ, {"HAS_EXIT": "0", "HAS_OUT": "set"}):
            self.cycle(advance=6.0)
            self.cycle(advance=1.0)
        self.assertIn("auth-apply has", self.trace_lines())
        self.assertFalse(os.path.exists(f"{self.run_dir}/presence.json"))

    def test_events_read_together_are_all_counted(self) -> None:
        t = self.now
        events = []
        for i in range(3):
            events += [(EV_KEY, KEY, 1, t + i * 0.5), (EV_KEY, KEY, 0, t + i * 0.5 + 0.2)]
        self.now = t + 1.2 + 3.0  # read late, in one go
        with contextlib.redirect_stdout(self.out):
            self.shell.cycle(events, self.now)
        self.assertEqual(["systemctl --no-block start rm10-web-reset.service"], self.trace_lines())

    def test_a_batched_hold_resets(self) -> None:
        events = [(EV_KEY, KEY, 1, self.now - 10.5)]
        with contextlib.redirect_stdout(self.out):
            self.shell.cycle(events, self.now)
        self.assertEqual(["factory-reset"], self.trace_lines())

    def test_a_look_that_fails_does_not_lose_a_release_or_stop_a_hold(self) -> None:
        with mock.patch.object(self.shell, "observe", side_effect=RuntimeError("boom")):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.cycle((EV_KEY, KEY, 1, self.now))
                self.cycle((EV_KEY, KEY, 0, self.now + 2.0), advance=2.0)  # a press of 2 s: not a reset
                self.assertEqual([], self.trace_lines())
                self.assertEqual(0, self.shell.gesture.count)
                self.assertIsNone(self.shell.gesture.down)
                self.cycle((EV_KEY, KEY, 1, self.now))
                self.cycle(advance=10.0)  # the look keeps failing, the hold still fires
        self.assertEqual(["factory-reset"], self.trace_lines())
        self.assertIn("boom", err.getvalue())

    def test_dropped_events_make_the_shell_read_the_key(self) -> None:
        self.shell.key_down = lambda: False
        self.cycle((EV_KEY, KEY, 1, self.now))
        self.cycle((0, 3, 0, self.now), (EV_KEY, KEY, 0, self.now + 0.1), (0, 0, 0, self.now + 0.1))
        self.assertIsNone(self.shell.gesture.down)
        self.cycle(advance=30.0)
        self.assertEqual([], self.trace_lines())

    def test_events_are_decoded_on_the_monotonic_clock_or_mapped_from_wall_time(self) -> None:
        rb = self.rb
        data = rb.EVENT.pack(100, 500000, EV_KEY, KEY, 1) + rb.EVENT.pack(100, 700000, 0, 0, 0)
        self.assertEqual([(EV_KEY, KEY, 1, 100.5), (0, 0, 0, 100.7)], rb.decode(data, True, 999.0, 5.0))
        wall = rb.EVENT.pack(1_000_100, 500000, EV_KEY, KEY, 1)
        self.assertEqual([(EV_KEY, KEY, 1, 100.5)], rb.decode(wall, False, 200.0, 1_000_000.0))
        # A wall clock set forward after the stamp cannot put an event in the future of its own read
        self.assertEqual([(EV_KEY, KEY, 1, 150.0)], rb.decode(wall, False, 150.0, 1_000_000.0 - 1000))
        self.assertEqual([], rb.decode(b"\0" * 5, True, 0.0, 0.0))  # a torn record is dropped

    def test_a_forward_step_of_the_wall_clock_does_not_stretch_a_press(self) -> None:
        rb = self.rb
        # Pressed before the step, released after it, both read together with the offset of after the step
        data = rb.EVENT.pack(1_000_100, 0, EV_KEY, KEY, 1) + rb.EVENT.pack(1_001_100, 200000, EV_KEY, KEY, 0)
        events = rb.decode(data, False, 100.3, 1_001_000.0, 99.0)
        self.assertEqual(100.3, events[0][3])  # maps to before the previous read: a step, taken as of this read
        self.assertAlmostEqual(100.2, events[1][3], places=3)
        g = rb.Gesture()
        g.observe(rb.Seen(now=100.3, boot=5000.0))
        actions = []
        for e in events:
            actions += g.event(*e)
        actions += g.tick(100.3)
        self.assertNotIn(("factory_reset",), actions)

    def test_a_press_read_after_a_long_quiet_and_a_wall_step_is_not_stretched_back(self) -> None:
        rb = self.rb
        # The last read was at 100. Then the wall clock stepped +1 h; a short press stamped before the step is read at
        # 3700 with the offset of after it. It must not be placed back at the old read (a 3600 s press).
        data = rb.EVENT.pack(1_000_100, 0, EV_KEY, KEY, 1) + rb.EVENT.pack(1_000_100, 200000, EV_KEY, KEY, 0)
        events = rb.decode(data, False, 3700.0, 1_003_600.0, 100.0)
        self.assertEqual([3700.0, 3700.0], [e[3] for e in events])
        g = rb.Gesture()
        g.observe(rb.Seen(now=3700.0, boot=5000.0))
        actions = []
        for e in events:
            actions += g.event(*e)
        actions += g.tick(3700.0)
        self.assertNotIn(("factory_reset",), actions)
        self.assertEqual(1, g.count)

    def test_the_key_state_is_read_with_the_images_ioctl(self) -> None:
        rb = self.rb
        for (byte, down) in ((1, True), (0, False)):
            buf = bytearray(96)
            buf[51] = byte  # KEY_RESTART 408 = byte 51, bit 0
            with mock.patch.object(rb.fcntl, "ioctl", return_value=bytes(buf)) as ioctl:
                self.assertIs(down, rb.key_is_down(9))
            (fd, request, arg) = ioctl.call_args.args
            self.assertEqual((9, 0x80604518, 96), (fd, request, len(arg)))
        buf = bytearray(96)
        buf[50] = 0xFF  # other keys down
        with mock.patch.object(rb.fcntl, "ioctl", return_value=bytes(buf)):
            self.assertFalse(rb.key_is_down(9))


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



@unittest.skipUnless(os.path.exists(SCRIPT), "the image's overlay is not beside this folder")
class ApprovalEndToEndTest(unittest.TestCase):
    """The daemon's shell and the image's own approval helper, on a scratch tree."""

    def test_the_daemon_presses_and_root_counts(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = {"RM10_APPROVAL_RUN": tmp.name + "/run/a", "RM10_APPROVAL_STATUS": tmp.name + "/run/rm10-approval-status",
               "RM10_APPROVAL_STATE": tmp.name + "/state"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        spec = importlib.util.spec_from_file_location("approval_core", os.path.join(HELPERS, "approval_core.py"))
        assert spec is not None and spec.loader is not None
        core = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(core)
        core.by_button = lambda _k: True
        core.is_root_direct = lambda: True
        rb = load()
        shim = tmp.name + "/approval"
        put(shim, "#!/usr/bin/python3\nimport importlib.util, sys\n"
            f"s = importlib.util.spec_from_file_location('c', {os.path.join(HELPERS, 'approval_core.py')!r})\n"
            "m = importlib.util.module_from_spec(s); s.loader.exec_module(m); m.is_root_direct = lambda: True\n"
            "assert sys.argv[1] == 'press'; print(m.press(int(sys.argv[2])))\n", 0o755)
        paths = rb.Paths(tmp.name)
        paths.approval = shim
        shell = rb.Shell(paths, rb.Gesture())
        boot = core._now()
        self.assertFalse(shell.approval_waits(boot))
        subject = {"sha256": "ab" * 32, "size": 9}
        req = core.request("install", subject)
        self.assertTrue(shell.approval_waits(boot))
        self.assertFalse(shell.approval_waits(boot + 1000))
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            shell.do_press(req["presses"]["n"])
            shell.do_press(core.status()["presses"]["n"])
        self.assertTrue(core.status()["approved"])
        self.assertTrue(shell.approval_waits(boot))  # A burst too many is not the recovery gesture
        self.assertTrue(core.confirm_pressed("install", subject, req["id"]))
        self.assertFalse(shell.approval_waits(boot))


if __name__ == "__main__":
    unittest.main()
