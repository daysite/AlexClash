"""--idle-taps (owner 2026-11-14): the scheduler's rules and the live_play wiring (fake adb shell, no device)."""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fast_input as fi  # noqa: E402
import idle_taps as it  # noqa: E402
import live_play as lp  # noqa: E402
from test_fast_input import Pilot, play  # noqa: E402

HAND_X, HAND_Y = (279, 450, 621, 792), 1424          # lp.Layout(900, 1600)
PLAY = "input tap 279 1424; input tap 450 791"       # test_fast_input.Pilot: hand slot 0 -> board (0.5, 0.6), gap 0


class WaitPilot(Pilot):
    """WAIT before tick `play_from`, test_fast_input.Pilot's play from then on."""
    gate_tau = 0.35

    def __init__(self, play_from=10 ** 9, p_play=0.0):
        super().__init__()
        self.play_from, self.p_play = play_from, p_play

    def decide(self, f):
        if f["game_tick"] >= self.play_from:
            return super().decide(f)
        return {"play": False, "p_play": self.p_play, "gate_tau": self.gate_tau, "public_audit": {}}


def slot_of(cmd: str) -> int:
    """The hand slot a single-tap command lands on (it must be ON a hand card: never the board)."""
    m = re.fullmatch(r"input tap (-?\d+) (-?\d+)", cmd)
    assert m, cmd
    x, y = int(m.group(1)), int(m.group(2))
    assert abs(y - HAND_Y) <= 1600 * it.JITTER[1] + 1, cmd
    slot = min(range(4), key=lambda i: abs(x - HAND_X[i]))
    assert abs(x - HAND_X[slot]) <= 900 * it.JITTER[0] + 1, cmd
    return slot


def match(monkeypatch, tmp_path, pilot, fast=True, **kw):
    """One fake match with a tap due on every eligible wait frame -> (the commands sent in order, the log events)."""
    monkeypatch.setattr(it, "MIN_GAP", 0.0)
    for name in ("AFTER_PLAY", "GAP", "PAUSE", "LONG_PAUSE"):
        monkeypatch.setattr(it, name, (0.0, 0.0))
    made = []

    class Shell:
        def __init__(self, adb, env=None):
            self.sent = []
            made.append(self)

        def run(self, cmd, timeout=5.0):
            self.sent.append(cmd)
            return True

        def close(self):
            pass
    monkeypatch.setattr(fi, "PersistentShell", Shell)
    taps, ev = play(monkeypatch, tmp_path, pilot=pilot, pace=0.005, tap_gap_ms=0, fast_input=fast, **kw)
    sent = [c for s in made for c in s.sent if c != "true"] if fast else taps   # a dry run opens no shell at all
    return sent, ev


def test_scheduler_selftest():
    it._selftest()


def test_off_is_unchanged(monkeypatch, tmp_path):
    sent, ev = match(monkeypatch, tmp_path, WaitPilot(play_from=200))          # the flag is absent
    assert sent and all(c == PLAY for c in sent), sent
    assert not any(e["event"].startswith("idle_tap") for e in ev) and "idle_taps" not in ev[-1]   # idle_tap / idle_taps*: none
    assert not any("idle_wait_ms" in e for e in ev)


def test_on_taps_hand_cards_while_waiting_repeats_only_in_same_card_bursts(monkeypatch, tmp_path):
    sent, ev = match(monkeypatch, tmp_path, WaitPilot(), idle_taps=True)       # all WAIT
    slots = [slot_of(c) for c in sent]
    assert len(slots) >= 20
    assert len(set(slots)) == 4                                                # it goes through the whole hand
    bursts = [e["slots"] for e in ev if e["event"] == "idle_taps"]
    same = [b for b in bursts if len(set(b)) == 1]                             # JIA-147 (owner 12-03): one card, SAME_BURST taps
    mixed = [b for b in bursts if len(set(b)) > 1]                             # the rest: never the same card twice in a row
    assert same and mixed, bursts
    assert all(it.SAME_BURST[0] <= len(b) <= it.SAME_BURST[1] for b in same)
    assert all(it.BURST[0] <= len(b) <= it.BURST[1] and all(x != y for x, y in zip(b, b[1:])) for b in mixed)
    assert all(a[-1] != b[0] for a, b in zip(bursts, bursts[1:]))             # a burst opens on another card than the selected one
    assert [s for b in bursts for s in b] == slots[:sum(len(b) for b in bursts)]
    taps = [e for e in ev if e["event"] == "idle_tap"]                         # JIA-234: one line per idle tap, the point it sent
    assert [tuple(e["xy"]) for e in taps] == [tuple(int(v) for v in c.split()[2:4]) for c in sent]
    assert [e["slot"] for e in taps] == slots and all(isinstance(e["tick"], int) and "timed_out" not in e for e in taps)
    end = ev[-1]
    assert end["event"] == "end" and end["idle_taps"] == len(slots) and end["played"] == 0 and end["idle_waits"] == 0
    assert ev[0].get("idle_taps") is True and any(e["event"] == "idle_taps_on" for e in ev)


def test_a_play_after_idle_taps_is_the_unchanged_two_taps_and_keeps_its_distance(monkeypatch, tmp_path):
    """The first live match (11-14) put a first tap on another card before such a play: the game ignored the play's own
    card tap in 15 of 36 (two card taps in one game tick) and placed the first-tapped card. Never a third tap again."""
    sent, ev = match(monkeypatch, tmp_path, WaitPilot(play_from=200), idle_taps=True)
    first = next(i for i, c in enumerate(sent) if c.count("input tap") > 1)
    assert first >= 5 and all(c.count("input tap") == 1 for c in sent[:first])  # idle taps before the first play
    assert all(c == PLAY for c in sent[first:]), sent[first:]                   # every play: card, tile; nothing else after
    timing = [e for e in ev if e["event"] == "tap_timing"]
    # the fake match's frames are 5 ms apart: that play came right behind an idle tap and was told to wait for PLAY_GAP
    assert 0 < timing[0]["idle_wait_ms"] <= it.PLAY_GAP * 1000 and all("idle_wait_ms" not in e for e in timing[1:])
    assert ev[-1]["idle_waits"] == 1 and ev[-1]["confirmed"] >= 1


def test_the_wait_is_really_slept(monkeypatch):
    slept = []
    tap = it.IdleTaps(now=0.0)
    tap.tapped(10.0, 2)
    assert abs(tap.play_wait(10.04) - 0.11) < 1e-9 and tap.play_wait(10.2) == 0.0
    # live_play.play_input sleeps exactly what play_wait returns: its source says so (a fake match has no clock to check)
    src = (HERE / "live_play.py").read_text(encoding="utf-8")
    body = src[src.index("def play_input("):src.index("ui_mask = ")]
    assert "time.sleep(wait)" in body and "idle.play_wait(" in body and body.count("input tap") == 2, body
    v80 = (HERE.parents[1] / "L74" / "clapha" / "live_v80" / "brain_v80.py").read_text(encoding="utf-8")
    assert "time.sleep(wait)" in v80 and "self.idle.play_wait(" in v80 and "first=None" not in v80
    assert not slept


def test_no_idle_tap_when_the_model_is_close_to_playing(monkeypatch, tmp_path):
    sent, ev = match(monkeypatch, tmp_path, WaitPilot(p_play=0.3), idle_taps=True)   # 0.3 >= 0.5 x 0.35
    assert sent == [] and ev[-1]["idle_taps"] == 0


def test_without_fast_input_it_stays_off(monkeypatch, tmp_path):
    sent, ev = match(monkeypatch, tmp_path, WaitPilot(play_from=200), fast=False, idle_taps=True)
    assert sent and all(c == PLAY for c in sent), sent                          # adb.exe per tap: plays only
    off = [e for e in ev if e["event"] == "idle_taps_off"]
    assert off and "fast-input" in off[0]["why"] and ev[-1]["idle_taps"] == 0


def test_dry_run_sends_nothing(monkeypatch, tmp_path):
    orig = lp.play_match
    monkeypatch.setattr(lp, "play_match", lambda a, *r, **k: (setattr(a, "dry_run", True), orig(a, *r, **k))[1])
    sent, ev = match(monkeypatch, tmp_path, WaitPilot(), idle_taps=True)
    assert sent == [] and not any(e["event"].startswith("idle_taps") for e in ev)


def test_a_timed_out_idle_tap_ends_the_matchs_tapping(monkeypatch, tmp_path):
    for name in ("AFTER_PLAY", "GAP", "PAUSE", "LONG_PAUSE"):
        monkeypatch.setattr(it, name, (0.0, 0.0))

    class Shell:
        def __init__(self, adb, env=None):
            self.n = 0

        def run(self, cmd, timeout=5.0):
            self.n += 1
            return self.n <= 3                                                  # "true" and two idle taps answer

        def close(self):
            pass
    monkeypatch.setattr(fi, "PersistentShell", Shell)
    _, ev = play(monkeypatch, tmp_path, pilot=WaitPilot(), pace=0.005, tap_gap_ms=0, fast_input=True, idle_taps=True)
    stop = [e for e in ev if e["event"] == "stop"]
    assert stop and stop[0]["why"] == "tap_timeout" and stop[0]["input"] == "idle"
    lp.INPUTS.update(in_flight=0, last_t=0.0, timed_out=False)


def test_check_passes_and_reports_the_flag(monkeypatch, tmp_path, capsys):
    ck = tmp_path / "m.pt"
    ck.write_bytes(b"x")
    monkeypatch.setattr(sys, "argv", ["live_play.py", "--check", "--no-live-options", "--ckpt", str(ck), "--fast-input",
                                      "--idle-taps"])
    monkeypatch.setattr(lp, "GenPilot", lambda path, **kw: SimpleNamespace(feature_version=4,
                                                                           decision_options=kw["decision_options"]))
    assert lp.main() == 0
    out = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["check"] == "LIVE_CHECK_PASS" and out["idle_taps"] is True and out["fast_input"] is True


def test_real_gaps_and_pauses_are_in_range():
    """With the shipped constants: gaps inside a burst and pauses between bursts, on a clock that moves 10 ms a frame."""
    import random
    tap = it.IdleTaps(random.Random(7), now=0.0)
    now, last, in_burst, gaps, pauses = 0.0, None, False, [], []
    while now < 600:
        now += 0.01
        pos = tap.due(now, [0, 1, 2, 3])
        if pos is None:
            continue
        if last is not None:
            (gaps if in_burst else pauses).append(now - last)
        in_burst = tap.tapped(now, pos) is None
        last = now
    assert len(gaps) > 100 and it.GAP[0] <= min(gaps) and max(gaps) <= it.GAP[1] + 0.011
    assert len(pauses) > 50 and it.PAUSE[0] <= min(pauses) and max(pauses) <= it.LONG_PAUSE[1] + 0.011
    assert 0.1 < sum(p > it.PAUSE[1] + 0.011 for p in pauses) / len(pauses) < 0.4      # about one long pause in four
    assert time.monotonic() > 0
