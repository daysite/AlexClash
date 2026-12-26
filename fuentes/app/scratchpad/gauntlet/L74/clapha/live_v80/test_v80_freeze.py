"""A frozen battle clock is held, not treated as the end of the match (2026-11-15: 17 of 917 live matches stopped
`tick_stalled` after 3 s while the game had only frozen and then played on without us).
    icebow/.venv/Scripts/python.exe scratchpad/gauntlet/L74/clapha/live_v80/test_v80_freeze.py REC.frames.jsonl.gz [CKPT]
The real v80 match loop against a recorded match and a fake device; one frame of the recording is repeated for ~4 s
(a live freeze is exactly that: identical frames at 20 Hz), then the recording goes on.
Checks: with the old 3-s limit the match ends `tick_stalled` at the freeze (the live failure, reproduced); with the
shipped limit it is held, nothing is tapped while the clock stands, and decisions and plays go on after it."""
import argparse
import json
import sys
import tempfile
from pathlib import Path

import test_v80 as T                                    # loads live_play as LP and brain_v80 as B, as the v80 checks do

LP, B, lay = T.LP, T.B, T.lay
import fast_input  # noqa: E402

FREEZE_AT, COPIES, COPY_GAP = 1200, 70, 0.06           # line of the recording that freezes; 70 x 0.06 s = 4.2 s


def run(rec, pilot, limit):
    sink = Path(tempfile.mkdtemp())
    streamer = sink / 'stream.py'
    streamer.write_text("import gzip,sys,time\n"
                        f"for i,l in enumerate(gzip.open(sys.argv[1],'rt')):\n    if i>={limit}: break\n"
                        f"    for k in range({COPIES} if i=={FREEZE_AT} else 1):\n"
                        f"        sys.stdout.write(l); sys.stdout.flush(); time.sleep({COPY_GAP} if i=={FREEZE_AT} else 0.006)\n")
    LP.ADB, LP.HERE = [sys.executable, str(streamer), rec], sink
    LP.RVA, LP.ROOT_CTX = '0x1', '0x2'
    LP.adb = lambda *x, **k: ''
    sent = []

    class Shell:                                         # the persistent adb shell: every command "runs" at once
        def __init__(self, adb, env=None):
            pass

        def run(self, cmd, timeout=5.0):
            if cmd != 'true':
                sent.append((len(rows_seen()), cmd))
            return True

        def close(self):
            pass

    def rows_seen():
        logs = list(sink.glob('live_play_*.jsonl'))
        return [json.loads(line) for line in open(logs[0], encoding='utf-8')] if logs else []
    fast_input.PersistentShell = Shell
    LP.INPUTS.update(in_flight=0, last_t=0.0, timed_out=False)
    a = argparse.Namespace(dry_run=False, ckpt='test', ckpt_source='test', ckpt_sha256='x', max_seconds=300, fast_input=True, tap_gap_ms=0,
                           stop_file=None, emote_spam='off', emote_interval_s=3.0, emote_gap_ms=150, emote_guard=0.75, emote_idle_p=0.1,
                           v80_search_stale=5, idle_taps=True)
    pilot.client_ok = True
    B.CAPTURES = sink / 'cap'
    why = B.play_match(a, pilot, lay, 'cpu', LP, start_timeout=30)
    rows = rows_seen()
    assert rows[0]['event'] == 'start' and rows[-1]['event'] == 'end', why
    return why, sent, rows


if __name__ == '__main__':
    rec = sys.argv[1]
    ckpt = sys.argv[2] if len(sys.argv) > 2 else str(T.GEN)
    pilot = B.V80Pilot(ckpt, 'cpu', argparse.Namespace())
    shipped = LP.CLOCK_FROZEN_S
    assert shipped >= 30, shipped

    LP.CLOCK_FROZEN_S = 3.0                             # the old rule: the live failure
    why, sent, rows = run(rec, pilot, 2400)
    stop = next(r for r in rows if r['event'] == 'stop')
    assert why == 'tick_stalled' and stop['why'] == 'tick_stalled', (why, stop)
    print(f"ok old 3-s rule: the match ends tick_stalled at tick {stop['tick']} ({sum(r['event'] == 'play' for r in rows)} plays), as live did")

    LP.CLOCK_FROZEN_S = shipped
    why, sent, rows = run(rec, pilot, 2400)
    ev = [r['event'] for r in rows]
    assert ev.count('clock_resumed') == 1, ev.count('clock_resumed')
    i0, i1 = ev.index('clock_frozen'), ev.index('clock_resumed')
    frozen_tick, res = rows[i0]['last_tick'], rows[i1]
    stop = next(r for r in rows if r['event'] == 'stop')   # the recording runs out ~1,200 lines later: that end is the harness's
    assert stop.get('tick', stop.get('last_tick', 0)) > frozen_tick + 500, stop
    assert res['from_tick'] == frozen_tick and res['tick'] > frozen_tick and 3.0 < res['frozen_s'] < 6.0, res
    # nothing decided or tapped while the clock stood: from the freeze's FIRST copy, not only from the 3-s log line
    first_copy = next(i for i, r in enumerate(rows) if r['event'] == 'decision' and r['tick'] == frozen_tick) if any(
        r['event'] == 'decision' and r['tick'] == frozen_tick for r in rows) else i0
    held = [r for r in rows[first_copy + 1:i1] if r['event'] in ('decision', 'play', 'idle_taps', 'ability')]
    assert not held, held[:3]
    assert not [c for n, c in sent if i0 < n <= i1], 'a tap was sent while the clock stood'
    after = [r for r in rows[i1:] if r['event'] == 'decision']
    plays_after = sum(r['event'] == 'play' for r in rows[i1:])
    assert len(after) >= 20 and plays_after >= 1, (len(after), plays_after)
    print(f"ok shipped {shipped:.0f}-s rule: clock stood {res['frozen_s']} s at tick {frozen_tick}, nothing decided or tapped meanwhile; "
          f"then {len(after)} decisions and {plays_after} plays; match ended {why}")
    print('ALL OK')
