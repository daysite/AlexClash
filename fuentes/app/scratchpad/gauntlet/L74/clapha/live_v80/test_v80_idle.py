"""--idle-taps on the v80 path (owner 2026-11-14): the real match loop against a recorded match and a fake device.
    icebow/.venv/Scripts/python.exe scratchpad/gauntlet/L74/clapha/live_v80/test_v80_idle.py REC.frames.jsonl.gz [CKPT]
Checks: idle taps land on hand cards only and never on the same card twice in a row except in a same-card burst (JIA-147,
owner 12-03: one card tapped SAME_BURST times); EVERY play is the unchanged two
taps (the first live match showed that a third tap on another card first makes the game place that card: idle_taps.py);
with the flag off not one command differs in form; with emote spam on the idle taps stay off."""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

import test_v80 as T                                    # loads live_play as LP and brain_v80 as B, as the v80 checks do

LP, B, lay = T.LP, T.B, T.lay
import fast_input  # noqa: E402
import idle_taps as it  # noqa: E402

HAND_X, HAND_Y = [lay.hand(i)[0] for i in range(4)], lay.hand(0)[1]


def run(rec, pilot, limit, **flags):
    sink = Path(tempfile.mkdtemp())
    streamer = sink / 'stream.py'
    streamer.write_text(f"import gzip,sys,time\nfor i,l in enumerate(gzip.open(sys.argv[1],'rt')):\n    if i>={limit}: break\n    sys.stdout.write(l); sys.stdout.flush(); time.sleep(float(sys.argv[2]))\n")
    LP.ADB, LP.HERE = [sys.executable, str(streamer), rec, '0.006'], sink
    LP.RVA, LP.ROOT_CTX = '0x1', '0x2'
    LP.adb = lambda *x, **k: ''
    sent = []

    class Shell:                                         # the persistent adb shell: every command "runs" at once
        def __init__(self, adb, env=None):
            pass

        def run(self, cmd, timeout=5.0):
            if cmd != 'true':
                sent.append(cmd)
            return True

        def close(self):
            pass
    fast_input.PersistentShell = Shell
    LP.INPUTS.update(in_flight=0, last_t=0.0, timed_out=False)
    a = argparse.Namespace(dry_run=False, ckpt='test', ckpt_source='test', ckpt_sha256='x', max_seconds=300, fast_input=True, tap_gap_ms=0, stop_file=None,
                           emote_spam='off', emote_interval_s=3.0, emote_gap_ms=150, emote_guard=0.75, emote_idle_p=0.1, v80_search_stale=5, **flags)
    pilot.client_ok = True
    B.CAPTURES = sink / 'cap'
    why = B.play_match(a, pilot, lay, 'cpu', LP, start_timeout=30)
    rows = [json.loads(line) for line in open(next(sink.glob('live_play_*.jsonl')), encoding='utf-8')]
    assert rows[0]['event'] == 'start' and rows[-1]['event'] == 'end', why
    return sent, rows


def hand_slot(x, y, exact=False):
    slot = min(range(4), key=lambda i: abs(x - HAND_X[i]))
    tol = (0, 0) if exact else (lay.w * it.JITTER[0] + 1, lay.h * it.JITTER[1] + 1)
    assert abs(x - HAND_X[slot]) <= tol[0] and abs(y - HAND_Y) <= tol[1], (x, y)
    return slot


def check(sent, rows):
    """-> (idle taps, plays sent with idle taps since the last play, plays without)."""
    taps = [[(int(x), int(y)) for x, y in re.findall(r'input tap (-?\d+) (-?\d+)', c)] for c in sent]
    plays = [r for r in rows if r['event'] == 'play']
    sel, n_idle, with_pre, without = None, 0, 0, 0
    k = 0
    for t in taps:
        if len(t) == 1 and t[0] != tuple(B_BUTTON):      # an idle tap: on a hand card (a repeat only in a same-card burst: bursts below)
            s = hand_slot(*t[0])
            sel, n_idle = s, n_idle + 1
        elif len(t) == 1:                                # the ability button
            continue
        else:
            p = plays[k]
            k += 1
            assert t == [tuple(p['tap_hand']), tuple(p['tap_board'])], ('every play: its card, its tile, nothing else', t, p)
            with_pre, without = with_pre + (sel is not None), without + (sel is None)
            sel = None
    assert k == len(plays), (k, len(plays))
    return n_idle, with_pre, without


if __name__ == '__main__':
    rec = sys.argv[1]
    ckpt = sys.argv[2] if len(sys.argv) > 2 else str(T.GEN)
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 2600
    B_BUTTON = (round(LP.BUTTON[0] * lay.w), round(LP.BUTTON[1] * lay.h))
    pilot = B.V80Pilot(ckpt, 'cpu', argparse.Namespace())
    sent, rows = run(rec, pilot, limit)                                    # the flag absent
    n_idle, with_pre, without = check(sent, rows)
    assert n_idle == 0 and with_pre == 0 and without > 0 and not any(r['event'].startswith('idle_taps') for r in rows) and 'idle_taps' not in rows[-1], 'off: unchanged'
    print(f'ok off: {without} plays, all two taps, no idle tap, no new log field')
    sent, rows = run(rec, pilot, limit, idle_taps=True)
    n_idle, with_pre, without = check(sent, rows)
    end = rows[-1]
    bursts = [r['slots'] for r in rows if r['event'] == 'idle_taps']
    assert any(r['event'] == 'idle_taps_on' for r in rows) and rows[0].get('idle_taps') is True
    assert n_idle >= 5 and end['idle_taps'] == n_idle and with_pre > 0, (n_idle, with_pre, end)   # the open-loop match may stop early
    assert bursts and all(1 <= len(b) <= max(it.BURST[1], it.SAME_BURST[1]) for b in bursts)
    # JIA-147 (owner 12-03): a burst is one card tapped SAME_BURST times, or cards never tapped twice in a row
    assert all(len(set(b)) == 1 or all(x != y for x, y in zip(b, b[1:])) for b in bursts), bursts
    held = [r['idle_wait_ms'] for r in rows if r['event'] == 'tap_timing' and 'idle_wait_ms' in r]
    assert end['idle_waits'] == len(held) and all(0 < ms <= it.PLAY_GAP * 1000 for ms in held), (end, held)
    assert not any('idle_prefix' in r for r in rows)
    waits = sum(r['event'] == 'decision' and r['choice'][0] == 'wait' for r in rows)
    print(f'ok on: {n_idle} idle taps in {len(bursts)} bursts over {waits} wait decisions; {with_pre} plays after idle taps and {without} others, '
          f'every one the unchanged two taps; {len(held)} of them waited behind an idle tap ({held} ms)')
    # emote spam on: idle taps stay off for the match
    orig = B.play_match

    def with_emotes(a, *r, **k):
        a.emote_spam = 'on'
        return orig(a, *r, **k)
    B.play_match = with_emotes
    sent, rows = run(rec, pilot, 900, idle_taps=True)
    B.play_match = orig
    off = [r for r in rows if r['event'] == 'idle_taps_off']
    assert off and 'emote' in off[0]['why'] and 'idle_taps' not in rows[-1] and not any(r['event'] == 'idle_taps' for r in rows), off
    print('ok emote spam on: idle taps off for the match')
    print('ALL OK')
