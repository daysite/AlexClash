"""Live brain for a Daybreak checkpoint (gen80x): live_play.py keeps the launch, navigation, supervisor and input shell; a checkpoint of this
kind plays through play_match() here instead of the GenPilot loop. Inputs and decisions are Daybreak's own code (pinned in daybreak/): its
LiveRecords + LivePlays -> PlayerView -> Agent, LiveBudget, new state per battle, LSTM carried for the whole battle.

Differences from Daybreak's play.py, every one on purpose:
- reader frames: the final clapha-inputs reader prints `queue`; adapt() turns it into the `commands` Daybreak reads.
- fair seat (owner 10-16: no opponent private info anywhere): the opponent's elixir is blanked on arrival and replaced by the public count, their plays
  count from landing. This is the SIM's GEN_FAIR seat (gen_seat.fair_inputs).
- taps: our Layout and input shell (screen in our 900x1600 frame). Emotes only with --emote-spam on; screen recording on a manual run and on each --clip-every clip match; no screenshots.
- hero button masks: tiles whose tap point falls under the hero ability button are illegal while the button shows (the button swallows the tap;
  live_play's W21 ui guard, same geometry). A touch-channel limit, not a play rule.
- lethal Log: the one live decision rule the owner keeps (decision_options.lethal_log_choice), after the model's forward so its LSTM stays in step.
- no tap can land: no touch before FIRST_TAP_TICK or once deploy_closed().
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(HERE / 'daybreak'))
from cr import observation as C  # noqa: E402
from cr.live_budget import LiveBudget, Pending  # noqa: E402
from cr.policy import Agent, load  # noqa: E402

_spec = importlib.util.spec_from_file_location('daybreak_play', HERE / 'daybreak' / 'play.py')
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

LOCAL = REPO / 'icebow' / 'data' / 'reader_172612006' / 'v80'   # git-ignored: reader binary, its launch values, unit tables
CAPTURES = REPO / 'icebow' / 'data' / 'v80_captures'            # git-ignored: per-match frames
TEMPERATURE = 0.05       # card and tile, as trained / as Daybreak deploys; when to play stays sampled
OVERLAP = True           # two cards may be outstanding (Daybreak's ledger)
INFO = 'fair'
INTERVAL_MS = 50         # one reader frame per tick: decisions land on the trained 5-tick cadence (at 100 ms: 6)
DECIDE_EVERY = 5   # owner wants 1; 1 and 2 broke live on this laptop 11-28 (stale frames 147-180 ms, search coverage down to 36%); W72 re-enables once decide_ms p90 < 50 and search keeps up
FAST_DECIDE = 'fp32'   # W72: the whole decision (forward + sampling) as one CUDA graph per object bucket (16/32/64/128), fast_decide.py. 'bf16' = the
                       # training decision servers' arithmetic; 'fp32' = the eager path's decisions (W72: 6429 / 6429 top choices); 'off' = the eager
                       # fp32 path (rollback: the code as before W72)
FIRST_TAP_TICK = 95      # the client takes no touch before this (docs/GAME_INTEGRATION.md rule 8); the model still decides from 90
READER_SILENT_S, BOTH_VISIBLE_FRAMES, MAX_ERRORS, ISSUE_TO_EXECUTE, SIDE_ERROR_RUN = 10.0, 40, 5, 21, 3
UNCONFIRMED_RUN, LATE_PLAYS, LATE_MEDIAN = 5, 12, 32   # bad-tap stops: each sets STOP and ends the run
# what a reader frame's unit-state block keeps in a capture: everything LiveRecords reads
US_KEEP = ('source', 'z', 'dx', 'dy', 'aim', 'aim_object', 'start', 'area_ms', 'area_life', 'hidden', 'immune', 'invisible', 'airborne',
           'shield', 'pushed', 'push_ms', 'hit_count', 'dash_ms', 'spawn_ms', 'jump_ms', 'surface', 'invisible_again_ms', 'hop', 'shot',
           'special_ms', 'daggers', 'buffs')
PRIVATE = ('elixir_raw', 'elixir_spent', 'elixir_wasted')


def local_config() -> dict:
    return json.loads((LOCAL / 'reader.json').read_text(encoding='utf-8'))


def client():
    """The piece of Daybreak's Client that LiveRecords reads; hero cards are already class 203 on this client."""
    tables = local_config()['tables']
    return P.Client(folder=LOCAL, name='mumu', tables=tables, tables_build=local_config()['build'], hero_card_class=None)


# ---- reader frames -> what Daybreak's live classes read ----------------------------------------------------------------------------
def own_side(frame):
    vis = [p['side'] for p in frame.get('players') or () if any(i >= 0 for i in p.get('hand_deck_indices') or ())]
    return vis[0] if len(vis) == 1 else None


def scrub(frame, owner, keep=()):
    """Owner 10-16: the opponent's true elixir leaves the frame before anything can read or log it. keep: the fields left in
    (--v80-opp-elixir exact: owner 12-03, JIA-148 / JIA-22: the client's exact opponent elixir [p+0x360] is an input, as in training)."""
    for p in frame.get('players') or ():
        if p['side'] != owner:
            for k in PRIVATE:
                if k not in keep:
                    p[k] = 0
    return frame


def adapt(frame, owner, slots=False):
    """The final reader's queue -> Daybreak's commands. Card plays only (kind 1): presses are tracked by the ledger through the button. A side the
    accounts cannot name (-1: a Training Camp bot) is the other player's. sequence: the card, enough for the key (owner, sequence, issue tick). Execution =
    issue + 21: measured on the device, 27 of 27 own plays' hand rotation and body (the reader's t2 prints the issue + 20 it falls back to on a live client)."""
    frame['queue_ok'] = 'queue' in frame
    frame['commands'] = [dict(owner=q['side'] if q['side'] in (0, 1) else 1 - owner, sequence=q['card'], issue_tick=q['t'], execute_tick=q['t'] + ISSUE_TO_EXECUTE,
                              card_id=q['card'], x=q['a'], y=q['b']) for q in frame.get('queue') or () if q.get('kind') == 1]
    if slots:   # --v80-opp-slots on (JIA-148): each command's deck slot, packed word bits 22-27 = slot + 1 (docs/re/commands-and-opponent-state.md)
        for c, q in zip(frame['commands'], [q for q in frame.get('queue') or () if q.get('kind') == 1]):
            c['slot'] = ((int(q['pd']) & 0xFFFFFFFF) >> 22 & 0x3F) - 1 if 'pd' in q else None
    return frame


def opp_heroes(frame, owner):
    """--v80-opp-slots (JIA-148): the hero / champion cards the other seat's ability controllers name (character id -> card,
    play.HERO_CARDS), held by the client from the battle's start; their deck slots are not."""
    them = next((p for p in frame.get('players') or () if p['side'] != owner), {})
    ids = {int(a.get('character_id', 0)) & 0xFFFFFFFF for a in them.get('abilities') or ()}
    return tuple(sorted(P.HERO_CARDS[c] for c in ids if c in P.HERO_CARDS))


_OPPSLOTS = None


def oppslots():
    """cr/oppslots.py of the training tree, loaded by path: one derivation for live, training and imitation (no second copy)."""
    global _OPPSLOTS
    if _OPPSLOTS is None:
        spec = importlib.util.spec_from_file_location('oppslots', REPO / 'scratchpad/gauntlet/L77/arms/db_port/cr/oppslots.py')
        _OPPSLOTS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_OPPSLOTS)
    return _OPPSLOTS


def fair_inputs(rec, issued, side, exact=False):
    """gen_seat.fair_inputs (the SIM's GEN_FAIR seat): the other seat's elixir = its public count, its plays only once landed.
    exact (--v80-opp-elixir exact): the record keeps the client's own value of the other seat's elixir."""
    from pipeline.opp_elixir_count import OppElixirCounter
    t, other = rec['tick'], 1 - side
    issued = [(tt, c) for tt, c in issued if c['owner'] == side or tt <= t]
    if exact:
        return rec, issued
    count = OppElixirCounter()
    for tt, c in sorted(((tt, c) for tt, c in issued if c['owner'] == other), key=lambda row: row[0]):
        count.play(tt, str(c['card_id']), C.COSTS.get(c['card_id']))
    players = [dict(p) for p in rec['lean']['state']['players']]
    for p in players:
        if p['owner'] == other:
            p['elixirRaw'] = int(round(count.at(t) * 10000))
    return dict(rec, lean=dict(rec['lean'], state=dict(rec['lean']['state'], players=players))), issued


# ---- --v80-inputs-v2 (W29 fix, 11-19; off = fair_inputs above, unchanged) ------------------------------------------------------------
# Regeneration: the counter's own schedule is kept. W29 measured the game's per-tick gain on our own elixir in 30 matches: 178 / 357 / 537 raw
# (67,072 of 67,081 / 58,534 of 58,584 / 17,745 of 17,774 tick pairs) = the counter's 0.0178 / 0.0357 / 0.0537, not 10000 / 56 = 178.57
# (cr/observation.py REGEN); with 1/56 the count ran up to 0.5 elixir high (W29_REPORT_fix.txt).
PRESS_UNKNOWN_COST = 1.0   # a carried press whose hero the cost table lacks (0 of 74 in W29's 30 matches): the most common hero press cost


def fair_inputs_v2(rec, issued, side, presses, exact=False):
    """fair_inputs, with two changes (W29 F1, F2):
    F2: the other seat's commands our queue has shown (LivePlays gives them 'seen', the tick the queue first showed them) stay in the list, so
        PlayerView's own rule (observation.opp_seen: in flight from 'seen' until it lands) decides, as training's list holds them.
    F1: its public elixir count also charges its hero / champion ability presses (`presses`: queue kind 2, see opp_press).
    Timing, as training's input (the engine's own elixir): a play or press executing at tick E is gone from the elixir from tick E on, and the
    engine takes it in the step from E - 1 to E, before that step's regeneration (with a full bar that tick's regeneration is not lost: W29
    measured the count one tick of regeneration low after every play made at 10 elixir). So each is counted only once E <= t, and charged at
    E - 1. Nothing still in flight is charged. exact (--v80-opp-elixir exact): the record keeps the client's own value instead."""
    from pipeline.opp_elixir_count import OppElixirCounter
    t, other = rec['tick'], 1 - side
    issued = [(tt, c) for tt, c in issued if c['owner'] == side or tt <= t or c.get('seen') is not None]
    if exact:
        return rec, issued
    events, last = [], None
    for tt, c in sorted(((tt, c) for tt, c in issued if c['owner'] == other and tt <= t), key=lambda row: row[0]):
        cost = C.COSTS.get(c['card_id'])
        if c['card_id'] == C.MIRROR:          # Mirror costs the mirrored card + 1, as the engine charges it (card_costs.json has 1)
            cost = C.COSTS.get(last) + 1 if C.COSTS.get(last) is not None else None
        events.append((tt - 1, str(c['card_id']), cost))
        last = c['card_id']
    events += [(p['execute_tick'] - 1, 'ability', p['cost']) for p in presses if p['execute_tick'] <= t and press_charged(p)]
    count = OppElixirCounter()
    for tt, key, cost in sorted(events, key=lambda row: row[0]):
        count.play(tt, key, cost)
    players = [dict(p) for p in rec['lean']['state']['players']]
    for p in players:
        if p['owner'] == other:
            p['elixirRaw'] = int(round(count.at(t) * 10000))
    return dict(rec, lean=dict(rec['lean'], state=dict(rec['lean']['state'], players=players))), issued


_HERO_COSTS = None


def _carrier_cost(frame, other, unit):
    """(carried, cost): whether a controller of the other seat holds `unit` in this frame, and that press's cost from assets/ability_costs.json,
    the file the engine charges presses from (cr/engine.py Engine.ability_costs: its 'abilities' by ability name; play.py ABILITY_COSTS: its
    'characters' by hero data id, the same values, W29 costs_check.py): the controller's character id, else the unit's card (hero class 203 read as
    26), else PRESS_UNKNOWN_COST."""
    global _HERO_COSTS
    if _HERO_COSTS is None:
        _HERO_COSTS = {int(r['card_id']): float(r['elixir_cost']) for r in P._COSTS['characters'].values()}
    them = next((p for p in frame.get('players') or () if p['side'] == other), {})
    a = next((a for a in them.get('abilities') or () if unit in (a.get('units') or ())), None)
    if a is None:
        return False, None
    cost = P.ABILITY_COSTS.get(int(a.get('character_id', 0)) & 0xFFFFFFFF)
    if cost is None:
        card = next((e['card_id'] for e in frame.get('entities') or () if e['category'] == unit), None)
        card = 26000000 + card % 1000000 if card is not None and card // 1000000 == 203 else card
        cost = _HERO_COSTS.get(card, PRESS_UNKNOWN_COST)
    return True, cost


def track_opp_presses(store, frame, other):
    """Every coherent frame: the other seat's presses (queue kind 2: t = issue tick, a = the pressing unit's object id) into `store`
    {(issue, unit): row}, -> the new rows. Our own presses are not touched (the ledger tracks them). As the engine charges them (W29 press_diag.py on
    the engine): a press costs only if its unit still carries the ability in the last frame before it executes (a press on a unit that died does
    nothing), and a second press of a unit issued while an earlier one of the same unit is still in flight does nothing."""
    tick, new = frame['game_tick'], []
    for q in frame.get('queue') or ():
        if q.get('kind') == 2 and (q['side'] if q['side'] in (0, 1) else other) == other and (q['t'], q['a']) not in store:
            dup = any(r['unit'] == q['a'] and r['issue_tick'] < q['t'] < r['execute_tick'] for r in store.values())
            store[(q['t'], q['a'])] = row = dict(issue_tick=q['t'], execute_tick=q['t'] + ISSUE_TO_EXECUTE, unit=q['a'], duplicate=dup,
                                                 carried=False, cost=None, first_seen=tick)
            new.append(row)
    for row in store.values():
        if tick < row['execute_tick']:
            carried, cost = _carrier_cost(frame, other, row['unit'])
            row['carried'] = carried
            if cost is not None:
                row['cost'] = cost
    return new


def press_charged(row):
    return row['carried'] and not row['duplicate'] and row['cost'] is not None


# ---- screen ------------------------------------------------------------------------------------------------------------------------
def world_xy(x, y, owner):
    """World units -> our board frame (me at the bottom): live_play.my_frame_xy."""
    x, y = (18000 - x, 32000 - y) if owner == 1 else (x, y)
    return x / 18000, 1 - y / 32000


def tap_point(lay, name, x, y, owner):
    """The screen point for world (x, y) as decode() gives it (a tile centre). The engine puts the 2 x 2 Tesla at (x - 500, y - 500) on both seats (pod_parity.py, 'placed'; a live command
    at a corner lands on that corner, 3 of 3 in the recording), so the tap aims at that corner through Layout's even offset, as live_play's own Tesla taps do."""
    if name == 'Tesla':
        return lay.board(world_xy(x - 500, y - 500, owner), owner, even=True)
    return lay.board(world_xy(x, y, owner), owner)


def button_tiles_box(lay, owner, point, box, mirror=False):
    """JIA-176 (--v80-button-box): [H, W] bool, tiles whose tap point lies inside the button's hit rectangle: box = (x0, x1, y0, y1)
    offsets in px from the button centre on a 900x1600 screen (libg 0x9A4940 presses on a release inside the clip's bounding
    rectangle), scaled to this screen; mirror: controller 2's button (bottom-left), the rectangle flipped left-right."""
    sx, sy = lay.w / 900, lay.h / 1600
    x0, x1 = (-box[1], -box[0]) if mirror else (box[0], box[1])
    out = np.zeros((C.H, C.W), bool)
    for row in range(C.H):
        for col in range(C.W):
            tx, ty = lay.board(world_xy(*C.rotate(col * 1000 + 500, row * 1000 + 500, owner), owner), owner)
            out[row, col] = point[0] + x0 * sx <= tx <= point[0] + x1 * sx and point[1] + box[2] * sy <= ty <= point[1] + box[3] * sy
    return out


def button_tiles(lay, owner, point, radius):
    """[H, W] bool in the seat's own view: tiles whose tap point lies inside the hero button's disc."""
    out = np.zeros((C.H, C.W), bool)
    for row in range(C.H):
        for col in range(C.W):
            sx, sy = lay.board(world_xy(*C.rotate(col * 1000 + 500, row * 1000 + 500, owner), owner), owner)
            out[row, col] = np.hypot(sx - point[0], sy - point[1]) < radius
    return out


# ---- the one decision rule -----------------------------------------------------------------------------------------------------------
class LethalLog:
    """Owner: the only live decision rule. decision_options' own functions with LIVE_OPTIONS' settings: --lethal-rocket log --lethal-log on --lethal-quiet 1.0
    --card-levels Rocket=16 Log=16. -> (hand slot, my-frame xy, target) when it fires."""

    def __init__(self):
        from pipeline import decision_options as D
        self.D, self.hist, self.own = D, None, []
        self.options = SimpleNamespace(lethal_rocket='log', lethal_log='on', lethal_quiet=1.0, card_levels=(('Log', 16), ('Rocket', 16)))

    @staticmethod
    def towers(frame):
        return [dict(side=e['side'], type='king' if abs(e['x'] - 9000) < 1500 else 'princess', x=e['x'], y=e['y'], hp=e['hp'], max_hp=e['max_hp'])
                for e in frame['entities'] if e['card_id'] < 0 and e['kind'] in (12, 13)]

    def landed(self, name, xy, tick, towers, side):
        """My landed Rocket / Log: the in-flight guard's row."""
        D = self.D
        if name == 'Rocket' or D.is_log(name):
            self.own.append((name, xy[0], xy[1], tick * 0.05, D.hp_after(self.hist or [], tick) or D.enemy_princess_hps(towers, side)))

    def choose(self, frame, tick, side, names, allowed):
        D, o = self.D, self.options
        towers = self.towers(frame)
        self.hist = D.record_hp(self.hist, tick, D.enemy_princess_hps(towers, side))
        if not any(n is not None and D.is_log(n) and ok for n, ok in zip(names, allowed)):
            return None
        skip = D.recently_hit(self.hist, tick, round(o.lethal_quiet / 0.05))
        t_sec = (tick + C.DEPLOY_DELAY) * 0.05
        slots = [i for i, n in enumerate(names) if n is not None and D.is_log(n) and allowed[i]]
        if not D._lethal_phase(o, t_sec, towers, side, D.LOG_HIT_TICKS):
            return None
        target = D.lethal_rocket_target(towers, side, 'Log', self.own, t_sec, levels=dict(o.card_levels), skip=skip)
        if target is None:
            return None
        from pipeline.model_tower import anchors
        return slots[0], (anchors()[4 if target['lane'] == 'L' else 5][0], D.LOG_CAST_Y_TILES / 32.0), target


# ---- the pilot live_play holds ---------------------------------------------------------------------------------------------------------
class V80Pilot:
    v80, gate_tau, legal_guard, match_seed = True, None, True, None
    feature_version = 'daybreak'

    def __init__(self, ckpt, device, a):
        self.model, self.vocab, saved = load(ckpt, device)
        self.model.temperature, self.model.overlap = TEMPERATURE, OVERLAP
        self.device, self.saved_version = device, saved.get('version')
        self.records = P.LiveRecords(client())
        a.extrapolate, a.afford_ticks, a.early_release_margin = 0, None, None   # the old brain's look-ahead: not used here; --check must not print them as if
        self.decision_options = SimpleNamespace(
            brain='daybreak v80', checkpoint_version=self.saved_version, temperature_card_tile=TEMPERATURE, when_to_play='sampled', overlap=OVERLAP,
            lstm='new per battle, carried whole battle', information=INFO, decide_every_ticks=DECIDE_EVERY, reader_interval_ms=INTERVAL_MS,
            reader=local_config()['binary'].rsplit('/', 1)[-1], play_delay_model='ledger: 22 until the queue shows the execute tick',
            rules='lethal Log only', barrel_decoy='off (not an input this model trained on)', ui_guard='hero button tiles masked',
            emotes=getattr(a, 'emote_spam', 'off'), screen_record='manual runs; --clip-every: the clip match only', fast_input=bool(getattr(a, 'fast_input', False)), tap_gap_ms=getattr(a, 'tap_gap_ms', None),
            unused_flags_of_the_old_brain_ignored='tau, extrapolate, afford-ticks, early-release, own-effects, hero button screenshots')
        self.inputs_v2 = getattr(a, 'v80_inputs_v2', 'off') == 'on'   # W29: off (default) = today's inputs, unchanged
        self.mrec = getattr(a, 'v80_mrec', 'off') == 'on'             # W49: off (default) = today's inputs, unchanged
        has = bool(getattr(self.model.config, 'mrec', False))
        if self.mrec != has:                                           # never play silently without (or with an unused) record
            raise SystemExit(f"--v80-mrec {'on' if self.mrec else 'off'} but the checkpoint {'has' if has else 'lacks'} the match-record network: "
                             f"{'a checkpoint with the record needs --v80-mrec on' if has else 'only a checkpoint with the record takes --v80-mrec on'}")
        if self.mrec:
            self.decision_options.mrec = ("on (W49): the match record (cr/matchrec.py: enemy cards seen, own cards punished, tower damage per lane, spell recency) "
                                          "is computed from the same decision records as the training's, and read next to the LSTM")
        self.evrec = getattr(a, 'v80_evrec', 'off') == 'on'           # W54: off (default) = today's inputs, unchanged
        has = bool(getattr(self.model.config, 'evrec', False))
        if self.evrec != has:                                          # never play silently without (or with an unused) event record
            raise SystemExit(f"--v80-evrec {'on' if self.evrec else 'off'} but the checkpoint {'has' if has else 'lacks'} the event-record network: "
                             f"{'a checkpoint with the event record needs --v80-evrec on' if has else 'only a checkpoint with the event record takes --v80-evrec on'}")
        if self.evrec:
            self.decision_options.evrec = ("on (W54): the event record (cr/eventrec.py: every play, press and tower change of the match so far, with each "
                                           "play's outcome) is built from the same decision records as the training's, and read by attention next to the LSTM")
        if getattr(self.model.config, 'push_pun', False):                 # W55 / W57: the punish head's coupling into the tile logits (tiles())
            from cr.policy import TILE_KEYS                               # policy.flat keeps only these: without the event tokens the coupling is skipped
            if not self.evrec or 'evrec_tok' not in TILE_KEYS:
                raise SystemExit('the checkpoint has the punish head (push_pun): it needs --v80-evrec on and daybreak/cr/policy.py with W55 TILE_KEYS')
            self.decision_options.push = ('on (W55): the punish head P(the opponent punishes this tile within 6 s, from the event record) joins the '
                                          'tile logits through push_pun_w[card] (learned in training; 0 = the network without it)')
        self.opp_elixir_exact = getattr(a, 'v80_opp_elixir', 'count') == 'exact'   # JIA-148 / JIA-22: count (default) = today's input
        self.opp_slots = getattr(a, 'v80_opp_slots', 'off') == 'on'                # JIA-148: off (default) = today's inputs
        has = bool(getattr(self.model.config, 'oppslot', False))
        if self.opp_slots != has:                                       # never play silently without (or with an unused) input
            raise SystemExit(f"--v80-opp-slots {'on' if self.opp_slots else 'off'} but the checkpoint {'has' if has else 'lacks'} the opponent-slot network: "
                             f"{'a checkpoint with it needs --v80-opp-slots on' if has else 'only a checkpoint with it (tools/oppslot_init.py) takes --v80-opp-slots on'}")
        if self.opp_elixir_exact:
            self.decision_options.opp_elixir = "exact (JIA-148): the client's own opponent elixir [p+0x360] is the input (training feeds the engine's), not the public count"
        if self.opp_slots:
            oppslots()
            self.decision_options.opp_slots = ("on (JIA-148): the opponent's hand / cycle by deck slot from the battle seed + their account word + each play's slot "
                                               "(L77/arms/db_port/cr/oppslots.py), a slot's card once played, their hero cards from the controllers")
        self.midtick = getattr(a, 'v80_midtick', 'off') == 'on'        # JIA-160: off (default) = today's decisions, unchanged
        box = getattr(a, 'v80_button_box', None)   # JIA-176: "x0,x1,y0,y1" px offsets from the button centre (900x1600); None = the disc
        self.button_box = tuple(float(v) for v in box.split(',')) if box else None
        if self.button_box:
            assert len(self.button_box) == 4, '--v80-button-box takes x0,x1,y0,y1'
            self.decision_options.button_box = f"{self.button_box} (JIA-176): the hero button's hit rectangle masks the tiles under it (libg 0x9A4940)"
        self.press_block = getattr(a, 'v80_press_block', None) or 'any'   # JIA-178: any (default) = today's ledger rule
        if self.press_block == 'controller':
            self.decision_options.press_block = ("controller (JIA-178): a press waits only for its own controller's pending press and "
                                                 "the elixir; a pending card or the other controller's press does not block it (libg 0x9A4A10)")
        self.two_buttons = getattr(a, 'v80_two_buttons', 'off') == 'on'   # JIA-174: off (default) = controller 1 only, one button, unchanged
        if self.two_buttons:
            self.decision_options.two_buttons = ("on (JIA-174): each hero / champion controller is pressed at its own button (controller 1 at "
                                                 "hero_button.BUTTON, controller 2 at its mirror, bottom-left) and each shown button masks its own tiles")
        if self.midtick:
            self.decision_options.midtick = ("on (JIA-160): no decision on a frame read while the client runs the next tick's command step (our card "
                                             "due next tick already out of the hand, its elixir paid, the counter not yet moved); the next frame decides")
        if self.inputs_v2:
            self.decision_options.inputs_v2 = ("on (W29): the opponent's queued plays reach the inputs from when our queue shows them (observation.opp_seen); "
                                               "its elixir count charges its hero presses, each play / press at the engine's tick")
        self.fast, self.fast_error = None, None        # W72: the graphs are captured at the first match's warm_up (shapes from its inputs)
        if FAST_DECIDE != 'off' and str(device).startswith('cuda'):
            import fast_decide
            self.fast = fast_decide.FastDecide(self.model, device, FAST_DECIDE)
        self.decision_options.fast_decide = (f'{FAST_DECIDE} (W72): forward + sampling in one CUDA graph per object '
                                             f'{"bucket " + str(list(self.fast.buckets)) if self.fast.buckets else "count"}, '
                                             'LSTM state on the device, one copy in and one out per decision' if self.fast else 'off: eager fp32')
        self.search_client = None
        if getattr(a, 'v80_search', 'off') == 'on':    # background placement search (search/): imported only with the flag on
            sys.path.insert(0, str(HERE / 'search'))
            import brain_search
            self.search_client = brain_search.make_client(a)
            self.decision_options.search = dict(mode='background, tap never waits', stale_limit_ticks=a.v80_search_stale, port=a.v80_search_port, keep_xbow=getattr(a, 'v80_search_keep_xbow', 'off') == 'on')
            if getattr(a, 'v80_search_now', 'off') == 'on':    # W45: absent / off = the line above, unchanged
                self.decision_options.search.update(now=f"on (W45): a play with no usable result for its card searches it on the spot, waits at most {a.v80_search_now_ms} ms", now_ms=a.v80_search_now_ms)

    def reset_match(self):       # main()'s between-match call; all per-battle state is made in play_match
        pass


def refuse_other_client(LP) -> str | None:
    """The reader and tables belong to one client build: refuse anything else, never guess. -> why, or None."""
    cfg = local_config()
    pm = LP.adb('shell', f"dumpsys package com.supercell.clashroyale | grep -m1 versionCode", timeout=10)
    if f"versionCode={cfg['build']}" not in pm:
        return f"client build changed ({pm.strip()[:60]}): the v80 reader and tables are for {cfg['build']}"
    lib = LP.adb('shell', "sha256sum $(dirname $(pm path com.supercell.clashroyale | sed -n 's/package://p' | head -1))/lib/x86_64/libg.so", timeout=15)
    if not lib.startswith(cfg['libg_sha256']):
        return f"libg sha differs ({lib[:16]}): the v80 reader is for {cfg['libg_sha256'][:16]}"
    binary = LP.adb('shell', f"sha256sum {cfg['binary']}", timeout=10)
    if not binary.startswith(cfg['binary_sha256']):
        return f"device reader missing or changed ({binary[:16]})"
    return None


def captures_on() -> bool:
    """Per-match frame captures: off via RAID_V80_CAPTURE=off or icebow/data/V80_CAPTURE containing 'off'."""
    if os.environ.get('RAID_V80_CAPTURE', '').strip().lower() == 'off':
        return False
    try:
        return (REPO / 'icebow' / 'data' / 'V80_CAPTURE').read_text(encoding='utf-8').strip().lower() != 'off'
    except OSError:
        return True


class NullFrames:
    """Frames stand-in when captures are off: same interface, nothing written."""

    def put(self, frame):
        pass

    def close(self):
        return dict(event='v80_capture', path=None, written=0, dropped=0, error=None, disabled=True)


class Frames:
    """Bounded background writer of the match's frames, trimmed to what the inputs read, so a match stays small on a nearly full disk; never waits in the loop."""

    def __init__(self, path):
        self.path, self.q, self.dropped, self.written, self.error = str(path), queue.Queue(2048), 0, 0, None
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self):
        try:
            with gzip.open(self.path, 'wt', compresslevel=1) as out:
                while (f := self.q.get()) is not None:
                    keep = {k: v for k, v in f.items() if k not in ('chain', 'clock', 'logic_raw')}
                    keep['entities'] = [dict({k: v for k, v in e.items() if k != 'us'},
                                             **({'us': {k: e['us'][k] for k in US_KEEP if k in e['us']}} if 'us' in e else {})) for e in f['entities']]
                    keep['players'] = [{k: v for k, v in p.items() if k not in ('slot_words', 'player_raw', 'address')} for p in f['players']]
                    out.write(json.dumps(keep, separators=(',', ':')) + '\n')
                    self.written += 1
        except Exception as exc:  # noqa: BLE001 -- a capture never ends a match
            self.error = repr(exc)

    def put(self, frame):
        try:
            self.q.put_nowait(frame)
        except queue.Full:
            self.dropped += 1

    def close(self):
        self.q.put(None)
        self.thread.join(timeout=20)
        return dict(event='v80_capture', path=self.path, written=self.written, dropped=self.dropped, error=self.error)


def catalog_name(card):
    from pipeline.obs_contract import _catalog_names
    return _catalog_names().get(int(card), str(card))


class Emotes:
    """--emote-spam on this path: live_play's emote_spam module and rules (one clock, reactions, then idle rolls; a card waits for the panel to close).
    One difference: this model samples its plays, so the guard is its own P(play) at a WAIT, not a gate tau: below P_PLAY a play followed within the hold
    4.4% of the time on 41,034 live WAITs (7.7% with the old 0.75 x tau). A failure here turns emotes off for the match; it never touches a decision."""
    P_PLAY = 0.05

    def __init__(self, a, lay, W, LP):
        self.ES, self.a, self.lay, self.W = LP.emote_spam, a, lay, W
        self.clock = self.ES.EmoteClock() if a.dry_run else self.ES.CLOCK
        self.send = (lambda cmd: True) if a.dry_run else LP.input_cmd
        self.react = self.ES.Reactions(a.emote_idle_p)
        self.n, self.holds, self.end, self.off = 0, 0, None, False

    def opp_landed(self, card):
        """Reactions.observe reads card names from the old pilot's observer; here the id goes through this path's own cost table."""
        if not self.off and float(C.COSTS.get(card, 0)) >= self.ES.BIG_CARD:
            self.react.push('big_card', self.ES.time.monotonic())

    def fail(self, tick, exc):
        self.off = True
        self.W(event='emote_error', tick=tick, why=repr(exc)[:300])

    def fire(self, tick, kind, target, **log):
        ok = self.clock.fire(self.send, self.ES.emote_cmd(self.lay.w, self.lay.h, self.a.emote_gap_ms, target))
        self.n += 1
        self.W(event='emote', tick=tick, n=self.n, kind=kind, target=target, **log, **({'dry_run': True} if self.a.dry_run else {}))
        return ok

    def observe(self, f, side, tick):
        if self.off:
            return
        try:
            self.react.observe(f, side, tick, (), self.ES.time.monotonic())
        except Exception as exc:                              # noqa: BLE001 -- see the class note
            self.fail(tick, exc)

    def hold(self, tick):
        """Before a card / ability tap: wait until the emote panel is closed."""
        wait = self.clock.hold()
        if wait > 0:
            self.holds += 1
            self.W(event='emote_hold', tick=tick, held_ms=round(wait * 1000))
            time.sleep(wait)

    def at_wait(self, tick, p_play):
        """A WAIT with nothing in flight. False = the input timed out."""
        if self.off or not self.clock.ready(self.a.emote_interval_s, busy=False, p_play=p_play, tau=1.0, guard=self.P_PLAY):
            return True
        try:
            pick = self.react.pick(self.ES.time.monotonic())
        except Exception as exc:                              # noqa: BLE001 -- see the class note
            self.fail(tick, exc)
            return True
        return pick is None or self.fire(tick, *pick, p_play=round(p_play, 4))

    def at_results(self, tick, both_vis):
        """About 0.5 s into the results screen (frames every 50 ms): win -> bottom-right, loss -> top-right, keeping the interval."""
        if self.off:
            return
        try:
            if both_vis == 10:
                self.end = self.react.result()
            if self.end and (self.clock.wait_s(self.a.emote_interval_s) == 0 or both_vis >= 20):
                time.sleep(self.clock.wait_s(self.a.emote_interval_s))
                self.fire(tick, self.end, self.ES.REACTIONS[self.end][0][0])
                self.end = None
        except Exception as exc:                              # noqa: BLE001 -- see the class note
            self.fail(tick, exc)


class Battle:
    """One battle's state and one decision: play_battle's body from Daybreak's play.py, kept in its order. tap_card / tap_button make the touches."""

    idle, tap_idle = None, None   # --idle-taps (owner 11-14, live_reader/idle_taps.py): set by play_match; None = off = unchanged

    def __init__(self, pilot, lay, owner, first, W, tap_card, tap_button, button_point, button_radius, dry_run, emotes=None, search=None):
        self.pilot, self.lay, self.owner, self.W, self.dry_run, self.emotes, self.search = pilot, lay, owner, W, dry_run, emotes, search
        self.tap_card, self.tap_button, self.button_point = tap_card, tap_button, button_point
        self.records = pilot.records
        self.records.reset()
        forms = next(p['deck_form_flags'] for p in first['players'] if p['side'] == owner)
        self.opp_tracker = None                    # --v80-opp-slots (JIA-148): None = off = today's inputs
        if getattr(pilot, 'opp_slots', False):
            them = next((p for p in first['players'] if p['side'] != owner), {})
            if first.get('rng') is None or len(them.get('account') or ()) < 2:   # no seed / account word: the keys stay, all zero (logged)
                self.opp_tracker = 'zeros'
                W(event='opp_slots_zeros', why='first frame lacks rng or the opponent account', tick=first.get('game_tick'))
            else:
                self.opp_tracker = oppslots().OppSlots(int(first['rng']), int(them['account'][1]), 1 - owner)
                self.opp_tracker.heroes = opp_heroes(first, owner)
        self.view = C.PlayerView(owner, pilot.vocab, C.cached_legal(), forms, mrec=pilot.mrec, evrec=pilot.evrec,   # W49 / W54: False = unchanged
                                 opp_slots=self.opp_tracker)
        self.agent = search.agent(pilot.model, pilot.device) if search else Agent(pilot.model, owner, pilot.device)
        if getattr(pilot, 'fast', None) is not None and pilot.fast.ready:   # W72: the eager agent stays inside, the fallback
            self.agent = pilot.fast.agent(self.agent)
        self.plays, self.budget = P.LivePlays(owner), LiveBudget(owner, overlap=OVERLAP)
        if getattr(pilot, 'press_block', 'any') == 'controller':   # JIA-178 --v80-press-block controller; absent = the ledger's default
            self.budget.press_block = 'controller'
        self.decided, self.reported, self.unknown_costs = None, 0, set()
        self.lethal = LethalLog()
        box = getattr(pilot, 'button_box', None)   # JIA-176 --v80-button-box: None = the disc of UI_BUTTON_R, unchanged
        self.ui_mask = button_tiles_box(lay, owner, button_point, box) if box else button_tiles(lay, owner, button_point, button_radius)
        # JIA-174 --v80-two-buttons: controller 2's button is controller 1's mirrored left-right (recorded live: 4 of 4 card taps at (72, 1178)
        # swallowed while it showed, 3 of them fired controller 2; 8 of 8 landed while it was absent). None = off = one button, unchanged
        self.points = (button_point, (lay.w - button_point[0], button_point[1])) if getattr(pilot, 'two_buttons', False) else None
        self.ui_masks = (self.ui_mask, button_tiles_box(lay, owner, self.points[1], box, mirror=True) if box else
                         button_tiles(lay, owner, self.points[1], button_radius)) if self.points else None
        self.taps, self.confirmed, self.fails, self.errors, self.infer_ms = {}, 0, 0, 0, []
        self.off_run, self.fail_run, self.lags, self.halt = 0, 0, [], None
        self.n = dict(decisions=0, cards=0, presses=0, lethal=0)
        self.v2 = bool(getattr(pilot, 'inputs_v2', False))
        self.opp_presses = {}                 # --v80-inputs-v2: (issue tick, unit) -> opp_press row, every opponent press our queue showed
        self.own_rows = {} if getattr(pilot, 'midtick', False) else None   # --v80-midtick (JIA-160): (issue tick, card) -> deck slot of our card plays

    def track(self, frame):
        """Every coherent frame: landings, ledger."""
        tick = frame['game_tick']
        if self.own_rows is not None:         # --v80-midtick (JIA-160)
            self.note_own_rows(frame)
        if self.v2:                           # W29 F1: the other seat's presses (queue kind 2; adapt() keeps card plays only, our own presses stay with the ledger)
            for row in track_opp_presses(self.opp_presses, frame, 1 - self.owner):
                self.W(event='opp_press', tick=tick, **row)
        landed = self.plays.update(frame)
        for t, c in landed[self.reported:]:
            mine = c['owner'] == self.owner
            self.W(event='landed' if mine else 'opponent', tick=t, card=c['card_id'], world=[c['x'], c['y']] if 'x' in c else None,
                   **{k: c[k] for k in ('issue_tick', 'execute_tick', 'first_seen_tick') if k in c})
            if not mine and self.emotes:                      # a landed play is public: the "big card" reaction
                self.emotes.opp_landed(c['card_id'])
            if mine:
                tap = self.taps.pop(c['card_id'], None)
                name = catalog_name(c['card_id'])
                if 'x' in c:
                    self.lethal.landed(name, world_xy(c['x'], c['y'], self.owner), t, LethalLog.towers(frame), self.owner)
                if tap:
                    self.confirmed += 1
                    err = None if 'x' not in c else round(((c['x'] - tap['world'][0]) ** 2 + (c['y'] - tap['world'][1]) ** 2) ** .5 / 1000, 3)
                    self.W(event='confirmed', tick=t, name=name, intended=tap['world'], err_tiles=err, decision_to_landing=t - tap['tick'],
                           latency_s=round(time.time() - tap['t'], 3))
                    # a side or mirror error would be catastrophic and silent: the game's own command says where each tap went (2 x 2 Tesla: 0.7 by design; a building on a
                    # standing building moves up to ~3)
                    self.off_run = self.off_run + 1 if err is not None and err > 3.5 else 0
                    if self.off_run >= SIDE_ERROR_RUN:
                        self.halt = 'v80_side_error', f'{self.off_run} plays in a row landed > 3.5 tiles from the tap: side or screen mapping error'
                    self.fail_run = 0
                    if tap['payable']:
                        self.lags.append(t - tap['tick'])
                        recent = sorted(self.lags[-LATE_PLAYS:])
                        if len(recent) == LATE_PLAYS and recent[LATE_PLAYS // 2] > LATE_MEDIAN:   # training 21-26; 43 cost 40+ points in the SIM
                            self.halt = 'v80_late_taps', f'median decision-to-landing {recent[LATE_PLAYS // 2]} ticks over the last {LATE_PLAYS} payable plays'
        self.reported = len(landed)
        for p in self.budget.update(frame):
            self.fails += 1
            self.fail_run += p.kind == 'card'
            if self.fail_run >= UNCONFIRMED_RUN:
                self.halt = 'v80_unconfirmed', f'{self.fail_run} card taps in a row never landed'
            self.taps.pop(p.card, None)
            self.W(event='unconfirmed', tick=tick, kind=p.kind, name=catalog_name(p.card) if p.card else 'ability', tap=p.tap,
                   **({'controller': p.slot} if p.kind == 'ability' else {}))
        for p in self.budget.confirmed:
            self.W(event='ability_confirmed', tick=tick, tap=p.tap, controller=p.slot)

    def due(self, tick, frame=None):
        due = tick >= P.FIRST_DECISION and (self.decided is None or tick >= self.decided + DECIDE_EVERY)
        if due and self.own_rows is not None and frame is not None and self.mid_tick(frame):
            self.W(event='midtick_skip', tick=tick)
            return False
        return due

    def note_own_rows(self, frame):
        """--v80-midtick (JIA-160): our card plays' deck slots from the queue (packed word bits 22-27 = slot + 1), kept 40 ticks."""
        tick = frame['game_tick']
        for q in frame.get('queue') or ():
            if q.get('kind') == 1 and q.get('side') == self.owner and 'pd' in q:
                self.own_rows[(q['t'], q['card'])] = ((int(q['pd']) & 0xFFFFFFFF) >> 22 & 0x3F) - 1
        for k in [k for k in self.own_rows if k[0] < tick - 40]:
            del self.own_rows[k]

    def mid_tick(self, frame):
        """--v80-midtick (JIA-160): a frame read while the client runs tick T + 1's command step, its counter still at T. Measured on 131 live
        matches: such a frame shows our card due at T + 1 already out of the hand, at the cycle's end and its cost paid (the queue row gone),
        and is read ~50 ms after T's counter moved (normal frames ~4 ms). Training's state at T has that card in hand."""
        tick = frame['game_tick']
        hand = next(p for p in frame['players'] if p['side'] == self.owner)['hand_deck_indices']
        return any(t + ISSUE_TO_EXECUTE == tick + 1 and slot not in hand for (t, _), slot in self.own_rows.items())

    def decide(self, frame, closed):
        owner, tick, budget = self.owner, frame['game_tick'], self.budget
        self.decided = tick
        started = time.perf_counter()
        record = self.records(frame)
        me = next(p for p in record['lean']['state']['players'] if p['owner'] == owner)
        exact = getattr(self.pilot, 'opp_elixir_exact', False)   # --v80-opp-elixir exact: False = unchanged
        if self.v2:
            rec, issued = fair_inputs_v2(record, self.plays.commands(reservations=budget.commands(), tick=tick), owner, list(self.opp_presses.values()), exact=exact)
        else:
            rec, issued = fair_inputs(record, self.plays.commands(reservations=budget.commands(), tick=tick), owner, exact=exact)
        if self.opp_tracker is not None and self.opp_tracker != 'zeros':
            self.opp_tracker.heroes = opp_heroes(frame, owner)
        inputs = self.view.step(rec, issued)
        elixir = me['elixirRaw'] / 10000
        hand = {h['handIndex']: h['cardId'] for h in me['hand']}
        costs = [round(float(h[0]) * 10, 6) for h in inputs['hand_float']]
        can_tap = tick >= FIRST_TAP_TICK and not closed
        ours = next(p for p in frame['players'] if p['side'] == owner)
        used = [a for a in ours.get('abilities') or () if a.get('character_id', -1)]
        if self.points:                                       # JIA-174: each shown button masks its own disc
            shown_k = [any(a['controller_slot'] == k + 1 and a.get('button', 1) not in (0, 1) for a in used) for k in (0, 1)]
            shown = any(shown_k)
            for k in (0, 1):
                if shown_k[k]:
                    inputs['legal'] = inputs['legal'] & ~self.ui_masks[k][None]
        else:
            shown = any(a.get('button', 1) not in (0, 1) for a in used)
            if shown:                                         # the button is on screen: its tiles are not reachable by a tap
                inputs['legal'] = inputs['legal'] & ~self.ui_mask[None]
        due = [budget.card_due(elixir, tick, i, hand[i], costs[i]) if i in hand and can_tap else None for i in range(4)]
        # off: the one on-screen button, controller 1's (JIA-174: controller 2's button sits at its mirror; --v80-two-buttons on presses both)
        button_slot = used[0]['controller_slot'] if used else None
        ready = [next((a for a in used if a['controller_slot'] == k + 1 and (self.points or k + 1 == button_slot) and a['button'] in (2, 4)
                       and not a.get('cooldown_ms') and a.get('charges', -1) != 0 and any(u >= 0 for u in a.get('units') or ())), None)
                 for k in (0, 1)]
        press_costs = P.ability_costs_now(ours, (None, None))
        budget.ability_costs = tuple(0.0 if c is None else float(c) for c in press_costs)
        for k in (0, 1):
            if ready[k] and press_costs[k] is None and ready[k].get('character_id') not in self.unknown_costs:
                self.unknown_costs.add(ready[k].get('character_id'))
                self.W(event='ability_cost_unknown', tick=tick, controller=k, character_id=ready[k].get('character_id'))
        ability_due = [budget.ability_due(elixir, tick, k) if ready[k] and press_costs[k] is not None and can_tap else None for k in (0, 1)]
        built = time.perf_counter()
        choice = self.agent.act(inputs, live_playable=[d is not None for d in due], live_abilities=[d is not None for d in ability_due])
        acted = time.perf_counter()
        self.infer_ms.append((acted - built) * 1000)
        self.n['decisions'] += 1
        if self.search:
            self.search.after_act(tick, self.agent, hand, budget)
        names = [catalog_name(hand[i]) if i in hand else None for i in range(4)]
        why, xy_rule = 'model', None
        rule = self.lethal.choose(frame, tick, owner, names, [d is not None for d in due])
        if rule is not None:                                  # the finisher: the model's forward has already run (its LSTM is in step)
            choice, xy_rule, target = ('card', rule[0], None, None), rule[1], rule[2]
            why = 'lethal_log'
            self.n['lethal'] += 1
        self.W(event='frame', t_dev=frame['sample_monotonic_us'] / 1e6, tick=tick, my_side=owner, elixir=elixir, backlog=frame.get('backlog', 0),
               opp_elixir_est=round(float(rec['lean']['state']['players'][1 - owner]['elixirRaw']) / 1e4, 3),
               ents=[[e['side'], e['x'], e['y'], e['card_id'], e['hp'], e['max_hp'], e['kind'], e['address']] for e in frame['entities']])
        self.W(event='decision', tick=tick, t_dev=frame['sample_monotonic_us'] / 1e6, decide_ms=round((acted - started) * 1000, 1), infer_ms=round((acted - built) * 1000, 1),
               backlog=frame.get('backlog', 0), choice=list(choice), why=why, value=round(self.agent.value, 3), p_what=[round(q, 4) for q in self.agent.p_what],
               playable=[d is not None for d in due], ability_ready=[d is not None for d in ability_due], ui_masked=bool(shown),
               public=dict(schema=1, source='v80', observer_side=owner, raw_tick=tick, own_elixir_raw=elixir,
                           own_hand=[dict(name=names[i], deck_index=next(h['deckSlot'] for h in me['hand'] if h['handIndex'] == i), cost=costs[i]) for i in sorted(hand)],
                           raw_bodies=[dict(side=e['side'], x=e['x'], y=e['y'], card_id=e['card_id'], hp=e['hp'], max_hp=e['max_hp'], kind=e['kind'], category=e['category'])
                                       for e in frame['entities'] if e['card_id'] == -1]))
        if self.emotes and choice[0] == 'wait' and can_tap and not budget.pending and not self.emotes.at_wait(tick, self.agent.p_what[1]):
            print('[live] an emote input timed out -- no more taps this match (it may still land late)', flush=True)
            return 'tap_timeout'
        if self.idle is not None and choice[0] == 'wait' and can_tap and not budget.pending and self.agent.p_what[1] < Emotes.P_PLAY:
            # --idle-taps: nothing of mine is unpaid and the model is clearly waiting -> maybe one tap on a random hand card
            # (never the board). Same thread and input channel as the plays, so none can come between a play's taps
            idle_pos = self.idle.due(time.monotonic(), sorted(hand))
            if idle_pos is not None:
                (hx, hy), (jx, jy) = self.lay.hand(idle_pos), self.idle.jitter(self.lay.w, self.lay.h)
                sent = self.tap_idle((hx + jx, hy + jy))
                # JIA-234: every idle tap's point (900x1600 px, the touch-down), hand slot and decision tick (JIA-211: a tap under the hero button?)
                self.W(event='idle_tap', tick=tick, t_dev=frame['sample_monotonic_us'] / 1e6, slot=idle_pos, xy=[hx + jx, hy + jy],
                       **({} if sent else {'timed_out': True}))
                if not sent:
                    print('[live] an idle tap timed out -- no more taps this match (it may still land late)', flush=True)
                    return 'tap_timeout'
                idle_done = self.idle.tapped(time.monotonic(), idle_pos)
                if idle_done is not None:                     # one line per burst
                    self.W(event='idle_taps', tick=tick, slots=idle_done)
        if choice[0] == 'ability' and ability_due[choice[1]] is not None:
            k = choice[1]
            self.W(event='ability', tick=tick, t_dev=frame['sample_monotonic_us'] / 1e6, why='model',
                   tap=list(self.points[k] if self.points else self.button_point), cost=budget.ability_costs[k],
                   elixir=elixir, **({'dry_run': True} if self.dry_run else {}), **({'controller': k} if self.points else {}))
            self.n['presses'] += 1
            if not self.dry_run:
                if self.emotes:
                    self.emotes.hold(tick)
                if not (self.tap_button(self.points[k]) if self.points else self.tap_button()):
                    return 'tap_timeout'
                budget.pending.append(Pending('ability', budget.ability_costs[k], tick, ability_due[k], k, charges=ready[k].get('charges', -1),
                                              used=ready[k].get('used'), cooldown_ms=ready[k].get('cooldown_ms', 0)))
        elif choice[0] == 'card':
            _, slot, x, y = choice
            card = hand.get(slot)
            payment = budget.card_due(elixir, tick, slot, card, costs[slot]) if card is not None else None
            if payment is not None:
                name = names[slot]
                if xy_rule is not None:                       # lethal Log: tower x, the forward-most own row (a tile centre), our frame
                    pixels, world = self.lay.board(xy_rule, owner), C.rotate(int(xy_rule[0] * 18000), int((1 - xy_rule[1]) * 32000), owner)
                    x, y = world
                else:
                    if self.search:
                        x, y = self.search.pick(tick, card, slot, x, y, inputs['legal'])
                    pixels = tap_point(self.lay, name, x, y, owner)
                self.n['cards'] += 1
                hand_pixels = self.lay.hand(slot)
                self.W(event='play', tick=tick, t_dev=frame['sample_monotonic_us'] / 1e6, name=name, forced=why != 'model', why=why, elixir=elixir, hand_pos=slot, world=[x, y],
                       xy=[round(v, 4) for v in world_xy(x, y, owner)], tap_hand=hand_pixels, tap_board=pixels, cost=costs[slot], due=payment,
                       outstanding=len([p for p in budget.pending if p.kind == 'card']), **({'lethal': target} if xy_rule is not None else {}),
                       **({'dry_run': True} if self.dry_run else {}))
                if not self.dry_run:
                    if self.emotes:
                        self.emotes.hold(tick)
                    idle_wait = None                          # --idle-taps: the play is the unchanged two taps. 11-14 live: a card tap in the
                    if self.idle is not None:                 # same game tick as another card tap is ignored (idle_taps.py), so a play
                        wait = self.idle.play_wait(time.monotonic())   # right behind an idle tap waits until PLAY_GAP has passed since it
                        if wait > 0:
                            time.sleep(wait)
                            idle_wait = round(wait * 1000)
                        self.idle.played(time.monotonic())
                    t_tap = time.time()
                    if not self.tap_card(hand_pixels, pixels):
                        return 'tap_timeout'
                    t_done = time.time()
                    self.W(event='tap_timing', tick=tick, decide_ms=round((acted - started) * 1000, 1), tap_ms=round((t_done - t_tap) * 1000),
                           sample_age_ms=round((t_tap - frame.get('host_recv', t_tap)) * 1000), frame_age_backlog=frame.get('backlog', 0), fast_input=True,
                           **({'idle_wait_ms': idle_wait} if idle_wait is not None else {}))
                    # a clean timing sample: payable now and nothing else unpaid (else the client may hold it for elixir)
                    self.taps[card] = dict(tick=tick, world=[x, y], t=t_tap, payable=elixir >= costs[slot] and not budget.pending)
                    budget.pending.append(Pending('card', costs[slot], tick, payment, slot, card, x, y))
        return None

    def summary(self):
        ms = sorted(self.infer_ms) or [0]
        extra = {'opp_presses': len(self.opp_presses), 'opp_presses_charged': sum(press_charged(p) for p in self.opp_presses.values())} if self.v2 else {}
        if self.view.mrec is not None:                        # W49: a record update that raised is counted, never fatal
            extra['mrec_errors'] = self.view.mrec.errors
        if self.view.evrec is not None:                       # W54: the same for the event record
            extra['evrec_errors'], extra['evrec_events'] = self.view.evrec.errors, len(self.view.evrec.events)
        fast = getattr(self.agent, 'n_fast', None)            # W72: decisions on the graphs, and why the battle left them (None: never)
        extra['fast_decide'] = FAST_DECIDE if fast is not None else f'off ({getattr(self.pilot, "fast_error", None) or "eager"})'
        if fast is not None:
            extra['fast_decisions'], extra['fast_error'] = fast, self.agent.error
        return dict(**self.n, **extra, infer_ms_p50=round(ms[len(ms) // 2], 1), infer_ms_p99=round(ms[len(ms) * 99 // 100], 1), infer_ms_max=round(ms[-1], 1),
                    vocab_misses=dict(self.pilot.vocab.misses.most_common(10)), tables_missing=dict(self.records.missing.most_common(10)))


def warm_up(pilot, frame, owner):
    """The first CUDA forward takes seconds: pay it on a throwaway view and LSTM, before the battle's own."""
    forms = next(p['deck_form_flags'] for p in frame['players'] if p['side'] == owner)
    view = C.PlayerView(owner, pilot.vocab, C.cached_legal(), forms, mrec=pilot.mrec, evrec=pilot.evrec,
                        opp_slots='zeros' if getattr(pilot, 'opp_slots', False) else None)   # JIA-148: the same keys as the battle's
    record = pilot.records(frame)
    inputs = view.step(record, [])
    Agent(pilot.model, owner, pilot.device).act(inputs, live_playable=[False] * 4, live_abilities=[False, False])
    if pilot.fast is not None and not pilot.fast.ready:   # W72: every bucket's graph once per process, before the first decision
        try:
            pilot.fast.prepare(inputs)
            print(f'[live] fast decide ({pilot.fast.mode}): graphs captured, ms per bucket {pilot.fast.capture_ms}', flush=True)
        except Exception as exc:                          # noqa: BLE001 -- the eager path plays instead, for the whole process
            pilot.fast, pilot.fast_error = None, f'capture failed: {exc!r}'[:300]
            print(f'[live] fast decide OFF: {pilot.fast_error}', flush=True)
    pilot.records.reset()


def play_match(a, pilot, lay, device, LP, start_timeout=None, renders=None, record=False, clip_caption=None) -> str:
    """One match in live_play's run loop -> the stop reason. Same log file, same stop reasons (LP.MATCH_OVER), same a.match_end for the nav.
    record: screenrecord + overlay_replay as live_play's own path (manual runs; with clip_caption, the --clip-every match: discord_clip.py instead); renders as there: a list = render in the background, None = render before returning."""
    stamp = time.strftime('%Y%m%d_%H%M%S')
    if not a.dry_run and not getattr(pilot, 'client_ok', False):
        why = refuse_other_client(LP)
        if why:
            print(f'[live] v80 REFUSED: {why}', flush=True)
            if a.stop_file:
                a.stop_file.touch()
            return 'v80_refused'
        pilot.client_ok = True
    log = open(LP.HERE / f'live_play_{stamp}.jsonl', 'w', encoding='utf-8')
    lock, stop = threading.Lock(), {'why': 'reader_stream_ended'}

    def W(**k):
        if k.get('event') == 'stop':
            stop['why'] = k['why']
        with lock:
            log.write(json.dumps(k, default=str) + '\n')
            log.flush()
    W(event='start', screen=[lay.w, lay.h], tau=None, dry_run=a.dry_run, ckpt=a.ckpt, ckpt_source=a.ckpt_source, ckpt_sha256=a.ckpt_sha256, device=device,
      decision_options=vars(pilot.decision_options), live_options=getattr(a, 'live_options', None), feature_version=pilot.feature_version,
      fast_input=bool(getattr(a, 'fast_input', False)), tap_gap_ms=getattr(a, 'tap_gap_ms', 0), deploy_end=LP.DEPLOY_END, **LP.emote_log(a),
      **({'idle_taps': True} if getattr(a, 'idle_taps', False) else {}))
    W(event='menu_guard_off', screen=[lay.w, lay.h])
    emotes = Emotes(a, lay, W, LP) if getattr(a, 'emote_spam', 'off') == 'on' else None
    search = None
    rec = LP.ScreenRec(stamp) if record else None
    cfg = local_config()
    # JIA-259, opt-in by reader.json "battle_settings": true (only with a sampler built with the field): every frame also carries
    # the battle header (gmt, lvlcap, cardlvlmin, trail) and the match log gets one battle_mode line; absent = as before
    battle_settings, mode_logged = bool(cfg.get('battle_settings')), False
    cmd = (f"{'CLAPHA_BATTLE_SETTINGS=1 ' if battle_settings else ''}"
           f"CLAPHA_LIBG_SHIFT={cfg['libg_shift']} {cfg['binary']} $(pidof com.supercell.clashroyale) {INTERVAL_MS} {LP.RVA} {LP.ROOT_CTX} --unified 0")
    procs, stopping, spawn_lock, q = [], threading.Event(), threading.Lock(), queue.Queue()
    last_tick = -1

    def stream():
        """As play_match's: a closed stream is logged and the reader restarted at most 3 times, never after the match's own stop."""
        for attempt in range(4):
            with spawn_lock:
                if stopping.is_set():
                    return
                p = subprocess.Popen(LP.ADB + ['shell', cmd], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=LP.ENV)
                procs.append(p)
            yield from p.stdout
            if stopping.is_set():
                return
            W(event='reader_closed', attempt=attempt, last_tick=last_tick)
            time.sleep(0.5)
        W(event='stop', why='reader_closed_4x')

    def pump():
        for ln in stream():
            q.put((time.time(), ln))
        q.put(None)
    threading.Thread(target=pump, daemon=True).start()
    gap = getattr(a, 'tap_gap_ms', 0) or 0
    tap_sleep = f' sleep {gap / 1000:g};' if gap > 0 else ''

    # Humanised drag (owner 12-11): L70/live/LIVE_DRAG = drag time in ms (e.g. 220) -> the card is dragged from the hand to
    # the board with `input swipe`, so the game shows the card's preview travelling; 'off' / absent = the two taps, unchanged.
    # A drag lands later than two taps by about its own duration: keep it short.
    try:
        drag_ms = int((REPO / 'scratchpad' / 'gauntlet' / 'L70' / 'live' / 'LIVE_DRAG').read_text().strip())
    except (OSError, ValueError):
        drag_ms = 0
    if drag_ms > 0:
        print(f'[live] humanised drag on: {drag_ms} ms per card', flush=True)
    import random as _rnd

    def tap_card(h, b):
        if drag_ms > 0:
            ms = max(80, int(drag_ms * _rnd.uniform(0.85, 1.15)))
            return LP.input_cmd(f'input swipe {h[0]} {h[1]} {b[0]} {b[1]} {ms}')
        return LP.input_cmd(f'input tap {h[0]} {h[1]};{tap_sleep} input tap {b[0]} {b[1]}')
    point = (round(LP.BUTTON[0] * lay.w), round(LP.BUTTON[1] * lay.h))

    def tap_button(p=point):   # JIA-174: --v80-two-buttons passes the controller's own point; off = point, unchanged
        return LP.input_cmd(f'input tap {p[0]} {p[1]}')

    def tap_idle(p):
        return LP.input_cmd(idle.touch_cmd(p[0], p[1]) if idle is not None else f'input tap {p[0]} {p[1]}')
    idle = None                                          # --idle-taps (owner 11-14): bursts of taps on hand cards at waits; off = unchanged
    if getattr(a, 'idle_taps', False) and not a.dry_run:
        from idle_taps import IdleTaps
        idle = IdleTaps(now=time.monotonic())
    t0, last_adv, seen_active, both_vis, reader_pid = time.time(), time.time(), False, 0, None
    last_rx, frozen_logged = time.time(), False          # last reader line (any); a >3 s clock freeze logged once
    battle, owner, end_f, end_side, frames_out = None, None, None, None, None
    try:
        if getattr(a, 'fast_input', False) and not a.dry_run:
            from fast_input import PersistentShell
            LP.FAST['shell'] = PersistentShell(LP.ADB, LP.ENV)
            if not LP.FAST['shell'].run('true'):
                LP.FAST['shell'] = None
                W(event='fast_input_unavailable', why='persistent adb shell did not answer; adb.exe per tap')
        if idle is not None and emotes:                  # an emote's second tap lands ON THE BOARD when its panel did not open:
            idle = None                                  # harmless with no card selected, a placement with one. Never both
            W(event='idle_taps_off', why='emote spam is on (its taps can land on the board; a selected card would be placed)')
        elif idle is not None and LP.FAST['shell'] is None:   # an idle tap through adb.exe would hold the loop ~75 ms
            idle = None
            W(event='idle_taps_off', why='needs --fast-input (a persistent adb shell)')
        elif idle is not None:
            W(event='idle_taps_on')
        while True:
            try:
                item = q.get(timeout=1.0)
            except queue.Empty:
                item = (None, '')
            if item is None:
                break
            t_recv, line = item
            newest = q.empty()
            now = time.time()
            if now - t0 > a.max_seconds:
                W(event='stop', why='max_seconds', last_tick=last_tick, clock_advancing=last_tick >= 0 and now - last_adv <= 3, max_seconds=a.max_seconds)
                break
            if start_timeout and last_tick < 0 and now - t0 > start_timeout:
                W(event='stop', why='no_battle_start')
                break
            if not line:
                if last_tick >= 0 and now - last_rx > READER_SILENT_S:   # silence = no LINE (a frozen clock still sends)
                    W(event='stop', why='reader_silent', last_tick=last_tick)
                    break
                continue
            last_rx = now
            try:
                f = json.loads(line)
            except ValueError:
                continue
            reader_pid = f.get('reader_pid', reader_pid)
            if not (f.get('battle_active') and f.get('coherent')):
                if seen_active and now - last_adv > LP.CLOCK_FROZEN_S:   # a reconnect shows no battle for a while
                    W(event='stop', why='battle_inactive')
                    break
                continue
            tick = int(f['game_tick'])
            verdict = LP.clock_verdict(tick, last_tick, now - last_adv)
            if verdict == 'wait':
                continue
            if verdict == 'stall':
                W(event='stop', why='tick_stalled', tick=tick)
                break
            advanced = last_tick >= 0 and tick > last_tick
            if tick > last_tick:
                if frozen_logged:                             # the measurement: how long freezes last and that play resumes
                    print(f'[live] battle clock moving again after {now - last_adv:.1f} s (tick {last_tick} -> {tick})', flush=True)
                    W(event='clock_resumed', tick=tick, from_tick=last_tick, frozen_s=round(now - last_adv, 2))
                    frozen_logged = False
                last_tick, last_adv = tick, now
            elif not frozen_logged and last_tick >= 0 and now - last_adv > 3:   # 2026-11-15: the game freezes 3 s+ and plays on;
                print(f'[live] battle clock frozen at tick {last_tick} -- holding (no input) up to {LP.CLOCK_FROZEN_S:.0f} s', flush=True)
                W(event='clock_frozen', tick=tick, last_tick=last_tick)   # LP.clock_verdict holds it (was: tick_stalled at 3 s)
                frozen_logged = True
            seen_active = True
            if battle_settings and not mode_logged:           # JIA-259: which mode and level cap this battle is, once per match
                W(event='battle_mode', tick=tick, game_mode=f.get('game_mode'), location=f.get('location'), arena=f.get('arena'),
                  settings=f.get('settings'))
                mode_logged = True
            side = own_side(f)
            if side is None:                                  # both hands: the results / replay screen. No hand at all: not ready yet
                if frames_out is not None and both_vis == 0 and owner is not None:   # one results frame: the opponent's deck, public now, for later comparison with the SIM
                    frames_out.put(scrub(f, owner, keep=('elixir_raw',) if getattr(pilot, 'opp_elixir_exact', False) else ()))
                both_vis += any(all(i >= 0 for i in p.get('hand_deck_indices') or (-1,)) for p in f.get('players') or ()) if owner is not None else 0
                if emotes and owner is not None:
                    emotes.at_results(tick, both_vis)
                if both_vis >= BOTH_VISIBLE_FRAMES:
                    W(event='stop', why='battle_over_hands_visible', tick=tick)
                    break
                continue
            both_vis = 0
            if owner is None:
                owner = side
                W(event='roster', owner=owner, tick=tick)
            end_f, end_side = f, owner
            scrub(f, owner, keep=('elixir_raw',) if getattr(pilot, 'opp_elixir_exact', False) else ())   # JIA-148: default () = unchanged
            adapt(f, owner, slots=getattr(pilot, 'opp_slots', False))
            f['backlog'], f['host_recv'] = q.qsize(), t_recv
            if frames_out is None:
                if captures_on():
                    CAPTURES.mkdir(parents=True, exist_ok=True)
                    frames_out = Frames(CAPTURES / f'live_play_{stamp}.frames.jsonl.gz')
                else:
                    frames_out = NullFrames()
                warm_up(pilot, f, owner)
            frames_out.put(f)
            if emotes:
                emotes.observe(f, owner, tick)
            if f.get('failure') != 'none' or not f.get('queue_ok'):
                continue
            if battle is None:
                radius = LP.UI_BUTTON_R * lay.w
                if getattr(pilot, 'search_client', None) is not None:
                    import brain_search
                    search = brain_search.Hook(pilot.search_client, a.v80_search_stale, W, owner, keep_xbow=getattr(a, 'v80_search_keep_xbow', 'off') == 'on',
                                              now=getattr(a, 'v80_search_now', 'off') == 'on', now_ms=getattr(a, 'v80_search_now_ms', 150))
                    search.start(f)
                battle = Battle(pilot, lay, owner, f, W, tap_card, tap_button, point, radius, a.dry_run, emotes, search)
                battle.idle, battle.tap_idle = idle, tap_idle
            if search:
                search.frame(f)
            try:
                battle.track(f)
                if battle.halt:
                    print(f'[live] v80 STOP: {battle.halt[1]}', flush=True)
                    W(event='stop', why=battle.halt[0], tick=tick, detail=battle.halt[1])
                    if a.stop_file:
                        a.stop_file.touch()
                    break
                if newest and advanced and battle.due(tick, f) and battle.errors < MAX_ERRORS:
                    why = battle.decide(f, LP.deploy_closed(tick))
                    if why:
                        W(event='stop', why=why, tick=tick)
                        break
            except Exception as exc:                          # noqa: BLE001 -- one bad frame must not end a Ranked match; repeated ones end the tapping, not the logging
                battle.errors += 1
                W(event='v80_error', tick=tick, why=repr(exc)[:300], errors=battle.errors)
                print(f'[live] v80 error at tick {tick}: {exc!r}', flush=True)
                if battle.errors == MAX_ERRORS:
                    print('[live] v80: too many errors: no more decisions this match, frames still logged', flush=True)
    finally:
        with spawn_lock:
            stopping.set()
        if LP.FAST['shell'] is not None:
            LP.FAST['shell'].close()
            LP.FAST['shell'] = None
        for p in procs:
            p.terminate()
        if reader_pid:                                        # exact PID; live_play's own cleanup pattern also matches this binary's name
            LP.adb('shell', f'kill {int(reader_pid)}', timeout=5)
        if frames_out is not None:
            W(**frames_out.close())
        if rec:
            try:
                W(event='recording', segments=rec.stop())
            except Exception as exc:                          # noqa: BLE001 -- a lost video must not lose the match's result
                print(f'[overlay] recording failed: {exc!r}', flush=True)
                rec = None
        towers = LP.tower_verdict(end_f, end_side)
        a.match_end = {'log': Path(log.name).name, 'towers': towers, 'battle': last_tick >= 0}
        stats = battle.summary() if battle else {}
        if search:
            stats['search'] = search.end()
        W(event='end', played=stats.get('cards', 0), confirmed=battle.confirmed if battle else 0, fails=battle.fails if battle else 0, seconds=round(time.time() - t0, 1),
          towers=towers, v80=stats, why=stop['why'], **({'emotes': emotes.n, 'emote_holds': emotes.holds} if emotes else {}),
          **({'idle_taps': idle.taps, 'idle_bursts': idle.bursts, 'idle_waits': idle.waits, 'idle_hold_ms': list(idle.hold)} if idle is not None else {}))
        log.close()
        print(json.dumps({'played': stats.get('cards', 0), 'confirmed': battle.confirmed if battle else 0, 'fails': battle.fails if battle else 0, 'log': log.name}), flush=True)
        if rec:                                               # as live_play: low priority, CPU only: the GPU is the next match's
            try:
                cmd = [sys.executable, str(LP.HERE / 'overlay_replay.py'), log.name, '--overlay', a.overlay]
                if clip_caption is not None:                  # --clip-every: the 60-s Discord clip (discord_clip.py renders, encodes, posts)
                    cmd = [sys.executable, str(LP.HERE / 'discord_clip.py'), log.name, '--caption', clip_caption, '--overlay', a.overlay]
                p = subprocess.Popen(cmd, env=dict(LP.ENV, CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS='2'), creationflags=getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0))
                if renders is not None:
                    renders.append((p, log.name))
                elif p.wait():
                    print(f'[overlay] render failed (exit {p.returncode}); re-render with overlay_replay.py {log.name}', flush=True)
            except Exception as exc:                          # noqa: BLE001 -- never mask the original error
                print(f'[overlay] render failed: {exc!r}; re-render with overlay_replay.py {log.name}', flush=True)
    return stop['why']
