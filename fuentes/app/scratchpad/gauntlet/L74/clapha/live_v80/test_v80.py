"""Checks of the v80 path. icebow/.venv/Scripts/python.exe test_v80.py [REC.jsonl.gz]  (with a recording: also the real match loop end to end against a fake device, dry and tapping)."""
import argparse, copy, gzip, json, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(HERE))
LR = REPO / 'scratchpad/gauntlet/L68/live_reader'
sys.path.insert(0, str(LR))
import importlib.util
spec = importlib.util.spec_from_file_location('live_play', LR / 'live_play.py')
LP = importlib.util.module_from_spec(spec)
sys.modules['live_play'] = LP
spec.loader.exec_module(LP)
import brain_v80 as B
GEN = REPO / 'icebow/data/models/ICEBOW/gen80x.pt'
CLXVI = REPO / 'icebow/data/models/ICEBOW/ICEBOW_Mark_CLXVI_LONGRUN.pt'
lay = LP.Layout(900, 1600)


def player(side, hand=(0, 1, 2, 3), elixir=50000):
    deck = [26000000, 26000023, 27000006, 28000003, 27000008, 26000010, 28000011, 28000012] if hand[0] >= 0 else []
    return dict(side=side, elixir_raw=elixir, elixir_spent=1, elixir_wasted=2, hand_deck_indices=list(hand), cycle_deck_indices=[], deck_card_ids=deck, deck_form_flags=[0] * len(deck), evo_progress=[0] * len(deck), abilities=[])


def test_scrub_and_adapt():
    f = dict(players=[player(0), player(1, (-1,) * 4, 77777)], queue=[dict(kind=1, side=1, t=100, t2=120, card=26000010, a=1, b=2), dict(kind=2, side=1, t=100, t2=120, card=-1, a=5000091, b=-1),
                                                                     dict(kind=1, side=-1, t=100, t2=120, card=26000021, a=3, b=4)])
    assert B.own_side(f) == 0
    B.scrub(f, 0)
    assert f['players'][1]['elixir_raw'] == 0 and f['players'][1]['elixir_spent'] == 0 and f['players'][0]['elixir_raw'] == 50000
    B.adapt(f, 0)
    assert f['queue_ok'] and len(f['commands']) == 2, 'presses are not card commands'
    assert f['commands'][0]['execute_tick'] == 121 and f['commands'][0]['owner'] == 1 and f['commands'][1]['owner'] == 1, 'unknown side = the other player'


def test_fair():
    rec = dict(tick=200, lean=dict(state=dict(players=[dict(owner=0, elixirRaw=11), dict(owner=1, elixirRaw=0)])))
    issued = [(190, dict(owner=1, card_id=26000010)), (210, dict(owner=1, card_id=26000021)), (215, dict(owner=0, card_id=26000000))]
    r, i = B.fair_inputs(rec, issued, 0)
    assert [t for t, _ in i] == [190, 215], 'their unlanded play is gone, ours stays'
    from pipeline.opp_elixir_count import OppElixirCounter
    c = OppElixirCounter()
    c.play(190, '26000010', 1)
    assert r['lean']['state']['players'][1]['elixirRaw'] == int(round(c.at(200) * 10000)) and r['lean']['state']['players'][0]['elixirRaw'] == 11


def test_screen_side_and_rotation():
    # the logged CLXVI tap: side 0, xy (0.8611, 0.6094) tapped (161, 802), landed 0.0 tiles off
    assert B.tap_point(lay, 'Xbow', 15500, 12500, 0) == (161, 802)
    for col, row in ((2, 13), (15, 8), (9, 0), (3, 14)):
        same = [B.tap_point(lay, 'Knight', *B.C.rotate(col * 1000 + 500, row * 1000 + 500, o), o) for o in (0, 1)]
        assert same[0] == same[1], 'the same tile of a seat\'s own view is the same screen point on both seats'
    # the Tesla: engine body = (x - 500, y - 500) on both seats; the tap is Layout's even path at that corner
    assert B.tap_point(lay, 'Tesla', 8500, 12500, 0) == lay.board(((8000) / 18000, 1 - 12000 / 32000), 0, even=True)
    assert B.tap_point(lay, 'Tesla', 10500, 18500, 1) == lay.board(((18000 - 10000) / 18000, 1 - (32000 - 18000) / 32000), 1, even=True)


def test_button_mask():
    point = (round(LP.BUTTON[0] * 900), round(LP.BUTTON[1] * 1600))
    m0, m1 = [B.button_tiles(lay, o, point, LP.UI_BUTTON_R * 900) for o in (0, 1)]
    assert (m0 == m1).all() and 0 < m0.sum() < 40, m0.sum()
    print('  hero button masks', int(m0.sum()), 'tiles of the own view: rows', sorted(set(m0.nonzero()[0].tolist())), 'cols', sorted(set(m0.nonzero()[1].tolist())))


def frame_towers(me_side, hp):
    es = []
    for side, y_k, y_p in ((0, 3000, 6500), (1, 29000, 25500)):
        es += [dict(side=side, x=9000, y=y_k, card_id=-1, hp=7728, max_hp=7728, kind=12)]
        for x in (3500, 14500):
            es += [dict(side=side, x=x, y=y_p, card_id=-1, hp=hp if side != me_side and x == 3500 else 4858, max_hp=4858, kind=13)]
    return dict(entities=es)


def test_lethal_log():
    names = ['Knight', 'Log', 'Tesla', 'Xbow']
    for side in (0, 1):
        L = B.LethalLog()
        hit = L.choose(frame_towers(side, 40), 4000, side, names, [True] * 4)    # overtime, enemy princess at 40 hp
        assert hit is not None and hit[0] == 1 and abs(hit[1][1] - 17.5 / 32) < 1e-9, hit
        tower_xy = B.world_xy(3500, 25500 if side == 0 else 6500, side)
        assert abs(hit[1][0] - tower_xy[0]) < 1e-6, ('the cast is in the tower\'s column', hit, tower_xy)
        print(f'  lethal Log side {side}: cast {hit[1]} target {hit[2]} tap {lay.board(hit[1], side)}')
        assert B.LethalLog().choose(frame_towers(side, 4000), 4000, side, names, [True] * 4) is None, 'no finisher on a healthy tower'
        assert B.LethalLog().choose(frame_towers(side, 40), 4000, side, ['Knight', 'Tesla', 'Xbow', 'Rocket'], [True] * 4) is None, 'Log only, never a Rocket'
        assert B.LethalLog().choose(frame_towers(side, 40), 1000, side, names, [True] * 4) is None, 'not in 1x while level on crowns'
        L = B.LethalLog()
        L.choose(frame_towers(side, 200), 3990, side, ['Knight', 'Tesla', 'Xbow', 'Rocket'], [True] * 4)
        assert L.choose(frame_towers(side, 40), 4000, side, names, [True] * 4) is None, 'quiet: something else is hitting it'


def test_side_error_stops():
    pilot = SimpleNamespace(vocab=None, records=SimpleNamespace(reset=lambda: None))
    b = B.Battle.__new__(B.Battle)
    b.owner, b.W, b.off_run, b.halt, b.taps, b.confirmed, b.reported, b.fails = 0, lambda **k: None, 0, None, {}, 0, 0, 0
    b.fail_run, b.lags = 0, []
    b.lethal = SimpleNamespace(landed=lambda *x: None)
    b.budget = SimpleNamespace(update=lambda f: [], confirmed=[])
    landed = []
    b.plays = SimpleNamespace(update=lambda f: landed)
    for i in range(3):
        b.taps[26000000 + i] = dict(tick=i, world=[3500, 8500], t=0, payable=False)
        landed.append((100 + i, dict(owner=0, card_id=26000000 + i, x=14500, y=23500)))
        b.track(dict(game_tick=100 + i, entities=[]))
    assert b.halt and b.halt[0] == 'v80_side_error', 'three mirrored landings stop the run'
    # five card taps in a row that never land
    b.halt, b.reported = None, len(landed)
    gone = [SimpleNamespace(kind='card', card=26000000, tap=1, slot=0)] * 5
    b.budget = SimpleNamespace(update=lambda f: gone, confirmed=[])
    b.track(dict(game_tick=500, entities=[]))
    assert b.halt and b.halt[0] == 'v80_unconfirmed'
    # twelve clean plays at 40 ticks: late
    b.halt, b.fail_run, b.off_run, b.lags = None, 0, 0, []
    b.budget = SimpleNamespace(update=lambda f: [], confirmed=[])
    for i in range(12):
        b.taps[26000100 + i] = dict(tick=1000 + i, world=[14500, 23500], t=0, payable=True)
        landed.append((1040 + i, dict(owner=0, card_id=26000100 + i, x=14500, y=23500)))
        b.track(dict(game_tick=1040 + i, entities=[]))
    assert b.halt and b.halt[0] == 'v80_late_taps', b.halt
    assert B.P.ABILITY_COSTS.get(1741956296) == 2.0, 'hero Ice Wizard press cost'


def test_checkpoint_kind():
    assert LP.daybreak_checkpoint(GEN) and not LP.daybreak_checkpoint(CLXVI)
    others = [p for p in (REPO / 'icebow/data/models/ICEBOW').glob('*.pt') if p.name not in ('gen80x.pt', 'spec1n_v40.pt', 'v40_press.pt')]
    t = time.perf_counter()
    wrong = [p.name for p in others if LP.daybreak_checkpoint(p)]
    print(f'  {len(others)} other checkpoints: none read as Daybreak ({(time.perf_counter() - t) * 1000 / max(len(others), 1):.1f} ms each)' if not wrong else wrong)
    assert not wrong


def lstm_and_state(frames):
    import numpy as np
    pilot = B.V80Pilot(str(GEN), 'cpu', argparse.Namespace())
    point = (818, 1224)
    fr = [copy.deepcopy(f) for f in frames[:400] if B.own_side(f) == 0]
    for f in fr:
        B.scrub(f, 0), B.adapt(f, 0)

    def run(warm):
        import torch
        torch.manual_seed(1)
        if warm:
            B.warm_up(pilot, copy.deepcopy(fr[0]), 0)
            torch.manual_seed(1)
        rows = []
        b = B.Battle(pilot, lay, 0, fr[0], lambda **k: rows.append(k), None, None, point, 72, True)
        assert b.agent.lstm is None
        states = []
        for f in fr:
            f = copy.deepcopy(f)
            b.track(f)
            if b.due(f['game_tick']):
                b.decide(f, False)
                states.append(b.agent.lstm)
        assert all(s is not None for s in states) and all(not (a[0] == c[0]).all() for a, c in zip(states, states[1:])), 'the state moves every decision, never reset'
        return [r['p_what'] for r in rows if r['event'] == 'decision'], b
    a, b1 = run(False)
    c, b2 = run(True)
    assert a == c, 'a warm-up leaves no trace in the battle'
    assert b1.agent is not b2.agent
    gaps = [r for r in a]
    print('  LSTM carried over', len(gaps), 'decisions; warm-up leaves no trace; a new Battle starts from None')
    return pilot


def test_clip_match():
    """Owner 11-09: the --clip-every match records and hands the log to discord_clip.py; a manual run renders the full overlay; record off spawns nothing."""
    import subprocess
    real_popen, saved = subprocess.Popen, {k: getattr(LP, k) for k in ('ADB', 'HERE', 'ScreenRec', 'adb', 'RVA', 'ROOT_CTX')}
    saved_cfg, spawned = B.local_config, []

    class Rec:
        def __init__(self, stamp):
            pass

        def stop(self):
            return [['seg.mp4', 1.0]]

    def popen(cmd, *x, **k):
        if any(str(c).endswith(('discord_clip.py', 'overlay_replay.py')) for c in cmd):
            spawned.append([str(c) for c in cmd])
            return SimpleNamespace(wait=lambda: 0, poll=lambda: 0, returncode=0)
        return real_popen(cmd, *x, **k)
    sink = Path(tempfile.mkdtemp())
    try:
        LP.ADB, LP.HERE, LP.ScreenRec, LP.adb, LP.RVA, LP.ROOT_CTX = [sys.executable, '-c', 'pass'], sink, Rec, lambda *x, **k: '', '0x1', '0x2'
        B.local_config, subprocess.Popen = (lambda: {'libg_shift': 0, 'binary': 'reader'}), popen
        pilot = SimpleNamespace(client_ok=True, decision_options=SimpleNamespace(), feature_version=0)
        a = argparse.Namespace(dry_run=True, ckpt='x.pt', ckpt_source='test', ckpt_sha256='x', max_seconds=60, stop_file=None, overlay='reader', fast_input=False, tap_gap_ms=0)
        for record, caption in ((True, 'clip caption'), (True, None), (False, None)):
            spawned.clear()
            B.play_match(a, pilot, lay, 'cpu', LP, record=record, clip_caption=caption)
            if not record:
                assert not spawned, spawned
            elif caption:
                assert len(spawned) == 1 and spawned[0][1].endswith('discord_clip.py') and spawned[0][3:] == ['--caption', caption, '--overlay', 'reader'], spawned
            else:
                assert len(spawned) == 1 and spawned[0][1].endswith('overlay_replay.py'), spawned
        logs = [json.loads(l) for p in sink.glob('live_play_*.jsonl') for l in open(p, encoding='utf-8')]
        assert sum(e['event'] == 'recording' for e in logs) == 2
    finally:
        subprocess.Popen, B.local_config = real_popen, saved_cfg
        for k, v in saved.items():
            setattr(LP, k, v)


class FakeAdb:
    """Stands in for the device: `shell READER` streams the recording; everything else answers like adb and is recorded."""


def test_emotes():
    a = argparse.Namespace(dry_run=False, emote_idle_p=1.0, emote_interval_s=3.0, emote_gap_ms=150)
    rows, sent = [], []
    fake = SimpleNamespace(emote_spam=LP.emote_spam, input_cmd=lambda c: (sent.append(c), True)[1])
    e = B.Emotes(a, lay, lambda **k: rows.append(k), fake)
    e.clock = LP.emote_spam.EmoteClock()
    assert e.at_wait(100, 0.5) and not sent, 'guard: the model is close to playing'
    assert e.at_wait(100, 0.0) and len(sent) == 1 and sent[0].startswith('input tap 88 1365;'), sent
    assert e.at_wait(101, 0.0) and len(sent) == 1, 'the interval holds'
    t = time.perf_counter()
    e.hold(101)
    assert 0.3 < time.perf_counter() - t < 0.7 and e.holds == 1, 'a card waits for the panel'
    e.observe('not a frame', 0, 1)                         # a bug in the reactions turns emotes off and raises nothing
    assert e.off and rows[-1]['event'] == 'emote_error' and e.at_wait(9999, 0.0)
    e = B.Emotes(a, lay, lambda **k: None, fake)
    e.opp_landed(26000000)                                 # Knight, 3
    assert not e.react.queue, e.react.queue
    e.opp_landed(26000009)                                 # Golem, 8: the big card reaction
    assert [q[0] for q in e.react.queue] == ['big_card'], e.react.queue


def e2e(rec, dry_run, pilot, delay=.006, device='cpu', emotes=False, limit=10 ** 9, during=None):
    import subprocess
    sink = Path(tempfile.mkdtemp())
    streamer = sink / 'stream.py'
    streamer.write_text(f"import gzip,sys,time\nfor i,l in enumerate(gzip.open(sys.argv[1],'rt')):\n    if i>={limit}: break\n    sys.stdout.write(l); sys.stdout.flush(); time.sleep(float(sys.argv[2]))\n")
    LP.ADB, LP.HERE = [sys.executable, str(streamer), rec, str(delay)], sink
    LP.RVA, LP.ROOT_CTX = '0x1', '0x2'
    sent = []
    LP.adb = lambda *x, **k: ''
    LP.input_cmd = lambda c, timeout=5: (sent.append(c), True)[1]
    a = argparse.Namespace(dry_run=dry_run, ckpt=str(GEN), ckpt_source='test', ckpt_sha256='x', max_seconds=300, fast_input=False, tap_gap_ms=0, stop_file=None,
                           emote_spam='on' if emotes else 'off', emote_interval_s=3.0, emote_gap_ms=150, emote_guard=0.75, emote_idle_p=0.1, v80_search_stale=5)
    pilot.client_ok = True
    if during:
        import threading
        threading.Thread(target=during, daemon=True).start()
    B.CAPTURES = sink / 'cap'
    why = B.play_match(a, pilot, lay, device, LP, start_timeout=30)
    log = next(sink.glob('live_play_*.jsonl'))
    rows = [json.loads(l) for l in open(log, encoding='utf-8')]
    ev = {}
    for r in rows:
        ev[r['event']] = ev.get(r['event'], 0) + 1
    end = rows[-1]
    print(f'  e2e dry={dry_run}: stop {why}; events {ev}; end {json.dumps(end)[:400]}; inputs sent {len(sent)}; match_end {a.match_end}')
    assert why in LP.MATCH_OVER or (not dry_run and why.startswith('v80_')) or limit < 10 ** 9, why    # open loop, taps cannot land: the bad-tap stop may fire; a cut stream ends on its own
    assert end['event'] == 'end' and rows[0]['event'] == 'start'
    if emotes:
        print('  emotes', end.get('emotes'), 'holds', end.get('emote_holds'), 'kinds', sorted({r['kind'] for r in rows if r['event'] == 'emote'}), 'errors', [r['why'] for r in rows if r['event'] == 'emote_error'])
        assert end.get('emotes') and not ev.get('emote_error')
    else:
        assert not ev.get('emote') and 'emotes' not in end and 'emote_spam' not in rows[0], 'off: no emote, no log change'
    assert (not sent) if dry_run else sent, 'dry run sends nothing; a real run sends taps'
    cap = list((sink / 'cap').glob('*.gz'))
    assert cap and cap[0].stat().st_size > 1000
    first = json.loads(gzip.open(cap[0], 'rt').readline())
    assert all(p['elixir_raw'] == 0 for p in first['players'] if not any(i >= 0 for i in p['hand_deck_indices'])), 'no opponent elixir in a capture'
    print(f'  capture {cap[0].stat().st_size / 1e6:.2f} MB; first_match_guard-style: ', end='')
    sys.path.insert(0, str(REPO / 'scratchpad/gauntlet/L74/ab'))
    import first_match_guard as G
    from live_ab import project
    hand = set()
    d = None
    for r in rows:
        if r['event'] == 'decision':
            hand |= {h['name'] for h in r['public']['own_hand']}
            d = d or project(r)
    print('deck verdict', G.deck_verdict(hand), 'towers seen', len(d['bodies']), 'side', d['side'])
    assert G.deck_verdict(hand)[0] is True and len(d['bodies']) == 6
    for r in rows:
        if not dry_run and r['event'] == 'play':
            break
    return rows


# ---- G4: the background search --------------------------------------------------------------------------------------------------------
SEARCH_DIR = '/mnt/c/Users/user/ClashBot/scratchpad/gauntlet/L74/clapha/live_v80/search'


def wsl(*cmd, wait=True):
    import os, subprocess
    env = dict(os.environ, MSYS_NO_PATHCONV='1')
    if wait:
        return subprocess.run(['wsl.exe', '-d', 'Ubuntu', '--', *cmd], capture_output=True, timeout=30, env=env)
    return subprocess.Popen(['wsl.exe', '-d', 'Ubuntu', '--', *cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)


def start_server():
    import socket
    p = wsl('bash', '-l', f'{SEARCH_DIR}/start_server.sh', wait=False)
    for _ in range(60):
        try:
            socket.create_connection(('127.0.0.1', 47080), timeout=.5).close()
            return p
        except OSError:
            time.sleep(.5)
    raise RuntimeError('server did not start')


def search_rows(rows):
    ev = [r for r in rows if r['event'] == 'search']
    why, used = {}, 0
    for r in ev:
        why[str(r['why'])] = why.get(str(r['why']), 0) + 1
    picks = sorted(r['pick_us'] for r in ev) or [0]
    return dict(plays=len(ev), why=why, changed=sum(r['changed'] for r in ev), pick_us_p50=picks[len(picks) // 2], pick_us_max=picks[-1], errors=[r for r in rows if r['event'] == 'search_error'][:2],
                v80_errors=[r['why'] for r in rows if r['event'] == 'v80_error'][:2])


def test_pick():
    # the tap's tile: the round's best when usable, else the model's, and never an exception
    import numpy as np
    sys.path.insert(0, str(HERE / 'search'))
    import brain_search as BS
    M, A, Z = (3500, 20500), [8500, 20500], [500, 20500]
    legal = np.ones((4, 32, 18), bool)
    blocked = legal.copy()
    blocked[0][20][8] = False
    good = dict(tick=98, card=7, cells=[A, list(M), Z], scores=[.5, .2, .1], best=A, wall_ms=40)

    def pick(res, st=None, tick=100, lg=legal):
        rows = []
        client = SimpleNamespace(latest=lambda: (res, st))
        h = BS.Hook(client, 5, lambda **k: rows.append(k), 0)
        return h.pick(tick, 7, 0, M[0], M[1], lg), rows[-1]['why'], rows[-1]['changed'], h.on

    assert pick(good) == (tuple(A), None, True, True)
    assert pick(None) == (M, 'no result yet', False, True)
    assert pick(dict(good, card=8)) == (M, 'other card', False, True)
    assert pick(good, tick=103) == (tuple(A), None, True, True) and pick(good, tick=104) == (M, 'stale', False, True)
    assert pick(dict(good, best=None)) == (M, 'no best', False, True)
    assert pick(good, lg=blocked) == (M, 'illegal now', False, True)
    assert pick(good, st=dict(tick=99, in_sync=False)) == (M, 'out of sync', False, True)
    assert pick(dict(good, scores=[.5, .5, .1])) == (M, None, False, True), 'a tie leaves the model tile'
    assert pick(dict(good, cells=[A, Z], scores=[.5, .1])) == (tuple(A), None, True, True), 'a model tile not searched is replaced'
    assert pick(dict(good, scores=[.5, None, .1])) == (tuple(A), None, True, True)
    # keep_xbow: an X-Bow stays on the model's tile; every other card, and everything with the switch off, as above
    XB = BS.XBOW
    hooked = lambda keep, card: (lambda r: (BS.Hook(SimpleNamespace(latest=lambda: (dict(good, card=card), None)), 5, lambda **k: r.append(k), 0, keep_xbow=keep).pick(100, card, 0, M[0], M[1], legal), r[-1]['why'], r[-1]['changed']))([])  # noqa: E731
    assert hooked(True, XB) == (M, 'xbow kept', False)
    assert hooked(True, 7) == (tuple(A), None, True)
    assert hooked(False, XB) == (tuple(A), None, True)
    rows = []
    h = BS.Hook(SimpleNamespace(latest=lambda: 1 / 0), 5, lambda **k: rows.append(k), 0)
    assert h.pick(100, 7, 0, *M, legal) == M and not h.on and rows[-1]['event'] == 'search_error'
    assert h.pick(101, 7, 0, *M, legal) == M


def test_flag_off(rec):
    # the pilot without the flag: no client, the plain Agent, nothing in decision_options
    from cr.policy import Agent
    a = argparse.Namespace()
    pilot = B.V80Pilot(str(GEN), 'cpu', a)
    assert pilot.search_client is None and not hasattr(pilot.decision_options, 'search')
    frames = [json.loads(l) for l in gzip.open(rec, 'rt')][:50]
    f = next(x for x in frames if B.own_side(x) is not None)
    B.scrub(f, B.own_side(f)), B.adapt(f, B.own_side(f))
    b = B.Battle(pilot, lay, B.own_side(f), f, lambda **k: None, None, None, (818, 1224), 72, True)
    assert type(b.agent) is Agent and b.search is None
    print('  flag off: no client, plain Agent, nothing in the settings')


def test_top_agent(rec):
    # with the flag on, the same draws give the same action as the plain sampler: the search adds no decision of its own
    import torch
    sys.path.insert(0, str(HERE / 'search'))
    import brain_search as BS
    from cr.policy import Agent
    a = argparse.Namespace()
    pilot = B.V80Pilot(str(GEN), 'cpu', a)
    frames = [x for x in (json.loads(l) for l in gzip.open(rec, 'rt')) if B.own_side(x) is not None][:900]
    owner = B.own_side(frames[0])
    same = n = 0
    agents = None
    ms = [[], []]
    views = None
    for f in frames:
        B.adapt(B.scrub(f, owner), owner)
        if f['game_tick'] < 90 or f['game_tick'] % 5:
            continue
        rec_ = pilot.records(f)
        if views is None:
            forms = next(p['deck_form_flags'] for p in f['players'] if p['side'] == owner)
            view = B.C.PlayerView(owner, pilot.vocab, B.C.cached_legal(), forms)
            agents = Agent(pilot.model, owner, 'cpu'), BS.TopAgent(pilot.model, owner, 'cpu')
            views = True
        x = view.step(rec_, [])
        torch.manual_seed(n)
        t0 = time.perf_counter()
        c0 = agents[0].act(x, live_playable=[True] * 4, live_abilities=[False, False])
        t1 = time.perf_counter()
        torch.manual_seed(n)
        c1 = agents[1].act(x, live_playable=[True] * 4, live_abilities=[False, False])
        t2 = time.perf_counter()
        same += c0 == c1
        n += 1
        ms[0].append((t1 - t0) * 1000), ms[1].append((t2 - t1) * 1000)
    ms = [sorted(m) for m in ms]
    print(f'  TopAgent vs Agent: {same}/{n} same action under the same draws; ms p50 plain {ms[0][n // 2]:.1f} top {ms[1][n // 2]:.1f}, p99 plain {ms[0][n * 99 // 100]:.1f} top {ms[1][n * 99 // 100]:.1f} (CPU)')
    assert same == n


def g4(rec):
    a = argparse.Namespace(v80_search='on', v80_search_stale=5, v80_search_port=47080)
    pilot = B.V80Pilot(str(GEN), 'cpu', a)
    assert pilot.decision_options.search['stale_limit_ticks'] == 5
    # 1. server down from the start: every play takes the model's tile, nothing waits
    wsl('bash', '-l', f'{SEARCH_DIR}/stop_server.sh')
    rows = e2e(rec, False, pilot, delay=.05, limit=500)
    s = search_rows(rows)
    dec = sorted(r['decide_ms'] for r in rows if r['event'] == 'decision')
    print('  server down:', s, 'decide_ms p50', dec[len(dec) // 2], 'p99', dec[len(dec) * 99 // 100])
    assert not s['errors'] and not s['v80_errors'] and set(s['why']) <= {'no result yet'} and all(not r['changed'] for r in rows if r['event'] == 'search')
    # 2. server up, killed mid-match, started again: clean fallback, then it catches up from the queue so far
    start_server()
    marks = {}

    def killer():
        time.sleep(35)
        marks['kill'] = time.time()
        wsl('bash', '-l', f'{SEARCH_DIR}/stop_server.sh')
        time.sleep(15)
        start_server()
        marks['back'] = time.time()
    rows = e2e(rec, False, pilot, delay=.05, limit=2000, during=killer)
    s = search_rows(rows)
    dec = sorted(r['decide_ms'] for r in rows if r['event'] == 'decision')
    print('  killed and restarted:', s, 'decide_ms p50', dec[len(dec) // 2], 'p99', dec[len(dec) * 99 // 100], 'marks', marks and round(marks.get('back', 0) - marks.get('kill', 0), 1))
    assert not s['errors'] and not s['v80_errors']
    ev = [r for r in rows if r['event'] == 'search']
    assert s['why'].get('None', 0) > 0, 'some plays used a finished round'
    for r in ev[:400]:
        if r['why'] is None:
            assert r['age'] <= 5 and r['result_card'] == r['card']
    print('  ticks of plays using a round:', [r['tick'] for r in ev if r['why'] is None][:40], 'fallbacks after the kill:', [(r['tick'], r['why']) for r in ev if r['why'] is not None][:12])
    wsl('bash', '-l', f'{SEARCH_DIR}/stop_server.sh')
    return rows


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'g4':
        test_flag_off(sys.argv[2])
        test_top_agent(sys.argv[2])
        g4(sys.argv[2])
        print('G4 OK')
        sys.exit(0)
    for t in (test_scrub_and_adapt, test_fair, test_screen_side_and_rotation, test_button_mask, test_lethal_log, test_side_error_stops, test_emotes, test_pick, test_checkpoint_kind, test_clip_match):
        t()
        print('ok', t.__name__)
    if len(sys.argv) > 1:
        frames = [json.loads(l) for l in gzip.open(sys.argv[1], 'rt')]
        pilot = lstm_and_state(frames)
        print('ok lstm')
        e2e(sys.argv[1], True, pilot)
        e2e(sys.argv[1], False, pilot)
        e2e(sys.argv[1], False, pilot, emotes=True)
        print('ok e2e')
    print('ALL OK')
