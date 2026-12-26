"""Reward system v2 (plan the-simulator-literally-runs-fuzzy-muffin.md section 1; W1 11-15). cr/rewards.py in db_ice2.

    t = Tracker(RUN/rewards.json, learning seats, tower_hp(start state), C.COSTS, start state)
    t.step(prev_state, state, raw_record, engine.played, tick, engine.pending) -> {seat: short-channel reward of this decision}
    t.finish(final state) -> {seat: terminal extras}      t.totals(seat) -> (rw, rwn)
rw = {key: weighted reward total over the game}, rwn = {key: unweighted quantity / count} (sparse: zero keys left out; "vs.KEY"
= the other side's quantity of a mine-minus-theirs term). Keys: "family.term.cell.cell..." (the table's cells: "cell.cell..."), plus
ledger, ledger.towers/units/bank, terminal.margin/crowns, book.*, diag.*. Units: tower units (one princess tower = 1), as
engine.potential.
  LAYER 1 ledger (v2, lead 11-15: a pure elixir ledger, playing a card is neutral, only results move it):
                  Phi(s, o) = crowns_o + lost hp fraction of their towers - own_tower x (crowns_opp + lost fraction of ours)
                              + rate x [(E_o - E_opp) + (V_o - V_opp)];  reward = ledger.weight x (Phi(s') - Phi(s)), no gamma
                  (E: elixir in the bank; V: sum over a side's non-tower entities with hp > 0 (troops and buildings, the huge
                  entity and the press's ice cube excluded) of cost / bodies the card deploys x hp / max_hp, base card for forms /
                  heroes / spawned units); one decision's difference clamped to +-LEDGER_CLAMP (book.ledger_clamp). A table with
                  the v1 keys ledger.material / ledger.bank is refused.
  press_freeze: per frozen enemy troop and decision, value x 0.25 s x (1.0 targets our tower / building, 0.5 lost hp, else 0).
  LAYER 2 detectors (TERMS): value in elixir / elixir-seconds / counts; reward = family x term x cell weight x value x "elixir"
                  (tower-unit terms without "elixir"); booked mine minus theirs unless own-only. Each event is paid once.
  LAYER 3 terminal: margin x engine.margin() + crowns x (crowns_o - crowns_opp); a 0-0 draw pays 0. The outcome stays in actors.py.
The table is re-read when its mtime changes (checked once per game, at Tracker()).
    python3 rewards.py      # self-check on hand-built states (no engine)
"""
from collections import defaultdict
import json
import math
import os
import sys

FREEZE = 2914410171  # IceWizardHero_FreezeBuff (assets/effect_ids.json); raw buff rows carry globalId, sourceOwner, sourceObjectId
RK, LOG, TOR, XBOW = 28000003, 28000011, 28000012, 27000008
CUBE = 203000023  # the press's IceWizardHero_IceCube: an own troop with this card id at the freeze centre (probe 11-15: hp 425)
ROCKET_R, TORNADO_R, LOG_HALF, LOG_LEN = 2000, 5500, 1950, 10100  # engine data: RocketSpell / Tornado radius, Log 3.9 x 10.1 tiles
STRUCT_PAD = 1500  # a tower / building counts as "in the blast" when its centre is within the spell's reach + 1.5 tiles
DT = 0.25  # s per decision (5 ticks)
HUGE_HP = 30000  # lead 11-15: entities with ~4.09M hp seen in priced states (a dummy / marker): left out of the ledger (book.huge_entity)
LEDGER_CLAMP = 3.0  # lead 11-15: one decision's ledger difference is clamped to [-3, +3] tower units (book.ledger_clamp)
_HUGE_SHOWN = [False]  # the first huge entity this process meets is printed once
PH = ('p1', 'p2', 'ot')
CLS = ('swarm', 'support', 'tank', 'other', 'building')
HALF = ('own', 'their')
# term: (family, unit, own-only, cell dimensions); the log key is term/cell/cell/...
TERMS = {
    'press_freeze': ('press', 'elixir_s', False, (PH, ('tower', 'building', 'killzone'), CLS)),  # x 1.0 / 1.0 / 0.5 (lead 11-15)
    'press_good': ('press', 'count', True, (PH,)),
    'press_mid': ('press', 'count', True, (PH,)),
    'press_low': ('press', 'count', True, (PH,)),
    'press_nothing': ('press', 'count', True, (PH,)),
    'combo_rt': ('combo', 'elixir', False, (('tower', 'notower'), HALF, PH)),
    'combo_n': ('combo', 'count', True, (('tower', 'notower'), HALF, PH)),
    'spell_value': ('spell', 'elixir', False, (('rocket', 'log', 'tornado'), CLS, PH, HALF)),  # tornado: bodies moved (count)
    'spell_whiff': ('spell', 'count', False, (('rocket', 'log'), PH, HALF)),
    'xbow_lock_s': ('xbow', 's', False, (('princess', 'king'), PH)),
    'xbow_no_lock': ('xbow', 'count', False, (PH,)),
    'king_activation': ('defence', 'count', False, (PH,)),
    'idle_damage': ('defence', 'tower', False, (('left', 'right', 'king'), PH)),
    'leak_s': ('tempo', 's', False, (PH,)),
}

_TABLES, _BAD, _UNKNOWN = {}, {}, set()


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def check(t):
    """Raise ValueError unless `t` is a usable table; report term names the code does not know (once, stderr)."""
    if not isinstance(t, dict):
        raise ValueError('the table is not a JSON object')
    for k in ('ledger', 'terminal', 'families', 'terms', 'deploy', 'cards'):
        if not isinstance(t.get(k, {}), dict):
            raise ValueError(f'"{k}" is not an object')
    old = [k for k in ('material', 'bank') if k in t.get('ledger', {})]
    if old:
        raise ValueError(f'ledger {old}: a v1 ledger table (material / bank); ledger v2 takes weight, own_tower, rate')
    for k in ('elixir', 'default_term_weight'):
        if k in t and not _num(t[k]):
            raise ValueError(f'"{k}" is not a number')
    for sec in ('ledger', 'terminal', 'families', 'deploy'):
        bad = [k for k, v in t.get(sec, {}).items() if not _num(v)]
        if bad:
            raise ValueError(f'"{sec}": not numbers: {bad[:5]}')
    bad = [k for k, v in t.get('cards', {}).items() if not (isinstance(v, list) and len(v) == 2 and all(_num(x) for x in v) and v[1] > 0)]
    if bad:
        raise ValueError(f'"cards": not [elixir, bodies > 0]: {bad[:5]}')
    for name, spec in t.get('terms', {}).items():
        if not isinstance(spec, dict) or not _num(spec.get('weight')):
            raise ValueError(f'term {name!r}: not an object with a numeric "weight"')
        cells = spec.get('cells', {})
        if not isinstance(cells, dict) or not all(_num(v) for v in cells.values()):
            raise ValueError(f'term {name!r}: "cells" is not an object of numbers')
        if name not in TERMS and name not in _UNKNOWN:
            _UNKNOWN.add(name)
            print(f'rewards2: table term {name!r} is not a detector (known: {sorted(TERMS)}); it pays nothing', file=sys.stderr, flush=True)


def load(path):
    """The table at `path`, re-read when its mtime changes. A missing / unreadable / invalid file keeps the previous good table
    (one warning per bad version on stderr); with no good table yet it raises (a run must not start on a broken table)."""
    path = str(path)
    hit = _TABLES.get(path)
    try:
        m = os.stat(path).st_mtime_ns
        if hit is not None and hit[0] == m:
            return hit[1]
        with open(path) as f:
            t = json.load(f)
        check(t)
    except (OSError, ValueError) as err:
        if hit is None:
            raise ValueError(f'rewards table {path}: {err}') from err
        key = (path, str(err))
        if key not in _BAD:
            _BAD[key] = True
            print(f'rewards2: table {path} not used ({err}); keeping the previous one', file=sys.stderr, flush=True)
        return hit[1]
    _TABLES[path] = (m, t)
    return t


def term_of(key):
    """'press.press_good.p1' -> 'press_good'; None for ledger / terminal / book / diag / vs. keys."""
    parts = key.split('.')
    return parts[1] if len(parts) > 1 and parts[1] in TERMS and parts[0] == TERMS[parts[1]][0] else None


def own_only(key):
    t = term_of(key)
    return t is not None and TERMS[t][2]


def phase(tick):
    return 'p1' if tick < 2400 else 'p2' if tick < 3600 else 'ot'


def rot(x, y, o):  # cr.observation.rotate: owner 1's frame
    return (18000 - x, 32000 - y) if o == 1 else (x, y)


class Tracker:
    def __init__(self, table, seats, start, costs, state0):
        if isinstance(table, dict):
            check(table)
        self.t = table if isinstance(table, dict) else load(table)
        self.cost, self.bval = {}, {}  # card -> (elixir, fell to the default 3); card -> ledger value of one full-hp body
        self.tgt = {}  # enemy-or-own body id -> its last non-None target_id (the engine empties it while a body is frozen)
        self.seats, self.start, self.costs = tuple(seats), start, costs
        self.cards = self.t.get('cards', {})  # ledger v2 body values: {card id (str): [elixir, bodies]} (build_rewards_table.py)
        self.dep = {int(k): v for k, v in self.t.get('deploy', {}).items()}  # bodies one play deploys (combo_sit.deploy_counts)
        L = self.t.get('ledger', {})
        self.lw, self.own_w = L.get('weight', 1.0), L.get('own_tower', 2.0)
        self.rate = L.get('rate', 0.025)  # tower units per elixir
        self.recent = ([], [])  # per owner: (tick, card % 1e6) of plays landed in the last 40 ticks (spawn bookkeeping)
        self.landings, self.land_open = [], []  # [owner, card, ledger change at the landing decision, at the next]: neutrality test
        pos = {e.id: (e.x, e.y) for e in state0.entities if e.id in start}
        self.tpos, self.side, self.king = pos, {}, {}
        self.own = ([], [])  # tower ids per owner
        for tid, (o, _, king) in start.items():
            x = rot(*pos[tid], o)[0]
            self.side[tid] = 'king' if king else 'left' if x < 9000 else 'right'
            self.own[o].append(tid)
            if king:
                self.king[tid] = o
        self.rw = {o: defaultdict(float) for o in self.seats}
        self.rwn = {o: defaultdict(float) for o in self.seats}
        self.wcache, self.deaths, self.ev = {}, [], []
        self.rockets, self.logs, self.tornados, self.presses = [], [], [], []
        self.awake, self.xbows = [False, False], {}
        self.freeze_seen, self.last_press = [-10 ** 9] * 2, [-10 ** 9] * 2
        self.huge = set()  # ids of the entities above HUGE_HP met this game
        self.prev = self.first = self._sum(state0)

    # ---- one pass over a state's entities ------------------------------------------------------------------------------
    def _sum(self, state):
        towers, V, alive, counts, rk, xb, present = {}, [0.0, 0.0], {}, defaultdict(int), (set(), set()), {}, [False, False]
        tgt, old, nd = {}, self.tgt, 0
        carriers = {u for p in state.players for a in p.abilities for u in a.units}
        for e in state.entities:
            o = e.owner
            if o not in (0, 1):
                continue
            if e.card == -1:  # towers; other card -1 buildings appear mid-game (seen: id 5000136): out, as search.score has them
                if e.id in self.start:
                    towers[e.id] = max(e.hp or 0, 0)
                continue
            present[o] = True
            if e.hp and max(e.hp, e.max_hp or 0) > HUGE_HP:  # not a unit: out of the ledger and every detector
                if e.id not in self.huge:
                    self.huge.add(e.id)
                    for s in self.seats:
                        self.rwn[s]['book.huge_entity'] += 1
                    if not _HUGE_SHOWN[0]:
                        _HUGE_SHOWN[0] = True
                        print(json.dumps(dict(rewards2_huge_entity=dict(id=e.id, owner=o, card=e.card, entity_type=e.entity_type,
                                                                        hp=e.hp, max_hp=e.max_hp, x=e.x, y=e.y, tick=state.tick))), flush=True)
                continue
            if e.hp:
                if e.hp > 0:
                    V[o] += self._vbody(e, carriers)
                    alive[e.id] = e
                    counts[(o, e.card)] += 1
                    nd += self._cost(e.card)[1]
                    t = e.target_id if e.target_id is not None else old.get(e.id)
                    if t is not None:
                        tgt[e.id] = t
                    if e.card == XBOW:
                        xb[e.id] = e
            elif e.card == RK and e.entity_type == 'projectile':
                rk[o].add(e.id)
        self.tgt = tgt
        S = dict(state=state, tick=state.tick, towers=towers, V=V, alive=alive, counts=counts, rk=rk, xb=xb, present=present,
                 el=[state.players[0].elixir, state.players[1].elixir], crowns=tuple(state.crowns), tgt=tgt, nbody=len(alive), ndef=nd,
                 carriers=carriers)
        lost = [0.0, 0.0]
        for tid, (o, full, _) in self.start.items():
            lost[o] += 1.0 - (towers[tid] / max(full, 1) if tid in towers else 0.0)
        S['lost'] = lost
        S['phi'] = [sum(self._parts(S, o)) for o in (0, 1)]
        return S

    def _parts(self, S, o):
        c, lost = S['crowns'], S['lost']
        return (c[o] + lost[1 - o] - self.own_w * (c[1 - o] + lost[o]), self.rate * (S['V'][o] - S['V'][1 - o]),
                self.rate * (S['el'][o] - S['el'][1 - o]) / 10000)  # raw elixir: 10,000 per elixir

    def _bval(self, card):
        """The ledger's value of one body at full hp: elixir / bodies one play puts on the board, from the table's "cards" (the
        engine data, every form: evolved 13xxxxxx, hero 203xxxxxx); a card it lacks: _cost / the "deploy" count of that exact id."""
        v = self.bval.get(card)
        if v is None:
            c = self.cards.get(str(card))
            v = self.bval[card] = c[0] / c[1] if c else self._cost(card)[0] / (self.dep.get(card) or 1)
        return v

    def _vbody(self, e, carriers):
        """A body's ledger value now. A hero form's bodies (203xxxxxx: the hero, its attachments, the ability's cubes) share one
        card id: the hero itself (the ability's carrier) holds the card's elixir, the others 0."""
        if e.card // 1000000 == 203:
            return self._cost(e.card)[0] * min(e.hp / max(e.max_hp or e.hp, 1), 1.0) if e.id in carriers else 0.0
        return self._bval(e.card) * min(e.hp / max(e.max_hp or e.hp, 1), 1.0)

    def _cost(self, card):
        """(elixir, defaulted): the card's cost, else its base card's (forms / heroes / spawned units: 26000000 + card % 1e6,
        the verifier's rule), else 3."""
        c = self.cost.get(card)
        if c is None:
            v = self.costs.get(card)
            if v is None or v < 0:
                v = self.costs.get(26000000 + card % 1000000)
            c = self.cost[card] = (v, False) if v is not None and v >= 0 else (3, True)
        return c

    def _value(self, e, counts):
        """combo_sit.values: cost / max(bodies the card deploys, live bodies of it), so a swarm counts once; a single-body card
        is never divided (two live copies of it are two plays)."""
        d = self.dep.get(e.card, 1)
        c = self._cost(e.card)[0]
        return c / max(d, counts.get((e.owner, e.card), 1)) if d > 1 else c

    def _cls(self, e):
        if e.card // 1000000 == 27:
            return 'building'
        if self.dep.get(e.card, 1) >= 3:
            return 'swarm'
        m = e.max_hp or 0
        return 'support' if m <= 1500 else 'tank' if m >= 3000 else 'other'

    def _w(self, key):
        w = self.wcache.get(key)
        if w is None:
            _, term, cell = (key.split('.', 2) + ['', ''])[:3]
            fam, unit, own_only, _ = TERMS.get(term, ('misc', 'count', False, ()))
            spec = self.t.get('terms', {}).get(term)
            tw = spec.get('weight', 0.0) if spec else self.t.get('default_term_weight', 0.0)
            cw = (spec or {}).get('cells', {}).get(cell, 1.0)
            conv = 1.0 if unit == 'tower' else self.t.get('elixir', 0.05)
            w = self.wcache[key] = (self.t.get('families', {}).get(fam, 1.0) * tw * cw * conv, own_only)
        return w

    def _note(self, o, key, v):  # rwn only (bookkeeping, diagnostics)
        if o in self.rwn:
            self.rwn[o][key] += v

    # ---- the decision ------------------------------------------------------------------------------------------------
    def step(self, prev_state, state, raw_record, played, tick=None, pending=()):
        P = self.prev if self.prev['state'] is prev_state else self._sum(prev_state)
        S = self._sum(state)
        self.ev = []
        ph = phase(P['tick'])
        for o in self.seats:  # the share of body-steps whose card cost fell to the default 3
            self.rwn[o]['diag.cost_bodies'] += S['nbody']
            self.rwn[o]['diag.cost_default'] += S['ndef']
        for i, e in P['alive'].items():
            if i not in S['alive']:
                self.deaths.append([S['tick'], e, self._value(e, P['counts']), False])
        if raw_record:
            self._record(P, S, raw_record, ph)
        self._xbow(P, S, ph)
        self._towers(P, S, ph, played, pending)
        for o in (0, 1):  # tempo: the quantity behind actors.py's overflow penalty
            if P['el'][o] >= 100000 and P['present'][1 - o]:
                self.ev.append((o, f'tempo.leak_s.{ph}', DT))
        self._presses(P, S)
        self._open(S, played)
        self._update(S, False)
        cut = S['tick'] - 200
        if self.deaths and self.deaths[0][0] < cut:
            self.deaths = [d for d in self.deaths if d[0] >= cut]
            self.tornados = [q for q in self.tornados if q['t'] >= cut or not q['done']]
        self._spawns(P, S, played)
        out = self._book()
        fill, self.land_open = self.land_open, []
        for o in self.seats:
            d = S['phi'][o] - P['phi'][o]
            for x in fill:
                if x[0] == o:
                    x[3] = d
            for p in played:
                if p['owner'] == o:
                    x = [o, p['card'], d, None]
                    self.landings.append(x)
                    self.land_open.append(x)
            if abs(d) > LEDGER_CLAMP:
                d = math.copysign(LEDGER_CLAMP, d)
                self.rwn[o]['book.ledger_clamp'] += 1
                if getattr(state, 'finalized', False) or state.result in (0, 1):
                    self.rwn[o]['diag.ledger_clamp_final'] += 1  # the game-ending step (e.g. a king falls): a real move, clamped too
            self.rw[o]['ledger'] += self.lw * d
            self.rwn[o]['ledger'] += d
            out[o] += self.lw * d
        self.prev = S
        return out

    def _spawns(self, P, S, played):
        """rwn diag.spawn_v / diag.spawn_n (ours) and diag.spawn_v_opp (theirs): ledger value of bodies that appear with no play of
        that card by their owner in the last 40 ticks (a spawner's units, a death spawn, ...). They move the ledger; not fixed."""
        now = S['tick']
        for p in played:
            self.recent[p['owner']].append((now, p['card'] % 1000000))
        for o in (0, 1):
            self.recent[o][:] = [r for r in self.recent[o] if r[0] >= now - 40]
        for i, e in S['alive'].items():
            if i in P['alive']:
                continue
            if any(c == e.card % 1000000 for _, c in self.recent[e.owner]):
                continue
            v = self._vbody(e, S['carriers'])
            for o in self.seats:
                if o == e.owner:
                    self.rwn[o]['diag.spawn_v'] += v
                    self.rwn[o]['diag.spawn_n'] += 1
                else:
                    self.rwn[o]['diag.spawn_v_opp'] += v

    def _record(self, P, S, rec, ph):
        t, awake = rec.get('tick', P['tick']), list(self.awake)
        for u in rec['units']:
            uid = u['nativeObjectId']
            ko = self.king.get(uid)
            if ko is not None:
                awake[ko] = bool(u.get('kingAwake'))
            bs = u.get('buffs')
            if not bs:
                continue
            for b in bs:
                if b.get('globalId') == FREEZE:
                    src, e = b.get('sourceOwner'), P['alive'].get(uid)
                    if src in (0, 1) and e is not None and e.owner != src:
                        self.freeze_seen[src] = t
                        if e.entity_type == 'troop' and e.card // 1000000 != 27:
                            v = self._value(e, P['counts']) * DT
                            self._note(src, 'press.freeze_raw', v)  # unweighted elixir-seconds frozen
                            thr, k = self._threat(e, src, P, S)
                            if k:
                                self.ev.append((src, f'press.press_freeze.{ph}.{thr}.{self._cls(e)}', v * k))
                    break  # stacked freezes: once per body
        for o in (0, 1):
            if awake[o] and not self.awake[o] and all(P['towers'].get(tid, 0) > 0 for tid in self.own[o] if self.side[tid] != 'king'):
                self.ev.append((o, f'defence.king_activation.{ph}', 1.0))
        self.awake = awake

    def _threat(self, e, o, P, S):
        """(cell, weight) of a frozen enemy body (lead 11-15): its target is one of our towers / buildings 1.0 (damage prevented);
        it lost hp (or died) during this decision 0.5 (frozen inside our kill zone); else 0 (freezing it only delays it)."""
        tg = e.target_id if e.target_id is not None else P['tgt'].get(e.id)  # frozen: the engine has emptied target_id
        if tg is not None:
            if tg in P['towers'] and self.start[tg][0] == o:
                return 'tower', 1.0
            b = P['alive'].get(tg)
            if b is not None and b.owner == o and b.card // 1000000 == 27:
                return 'building', 1.0
        now = S['alive'].get(e.id)
        if now is None or now.hp < e.hp:
            return 'killzone', 0.5
        return None, 0.0

    def _xbow(self, P, S, ph):
        for i, e in P['xb'].items():
            rec = self.xbows.setdefault(i, [e.owner, False])
            tg = e.target_id
            if tg is not None and tg in P['towers'] and self.start[tg][0] != e.owner:
                rec[1] = True
                self.ev.append((e.owner, f"xbow.xbow_lock_s.{'king' if self.start[tg][2] else 'princess'}.{ph}", DT))
        for i in [i for i in self.xbows if i not in S['alive']]:
            o, locked = self.xbows.pop(i)
            if not locked:
                self.ev.append((o, f'xbow.xbow_no_lock.{ph}', 1.0))

    def _towers(self, P, S, ph, played, pending):
        busy = {p['owner'] for p in pending} | {p['owner'] for p in played}
        idle = {}
        for tid, (o, full, _) in self.start.items():
            d = (P['towers'].get(tid, 0) - S['towers'].get(tid, 0)) / max(full, 1)
            if d <= 0:
                continue
            self._note(o, f'book.tower_lost.{self.side[tid]}.{ph}', d)
            if o not in idle:
                el, hand = P['el'][o], P['state'].players[o].hand
                idle[o] = o not in busy and el >= 40000 and any(h.card // 1000000 in (26, 27) and 0 <= h.cost * 10000 <= el for h in hand)
            if idle[o]:
                self.ev.append((o, f'defence.idle_damage.{self.side[tid]}.{ph}', d))

    # ---- ability presses ---------------------------------------------------------------------------------------------
    def _enemy_value(self, S, o, x, y, r):
        return sum(self._value(e, S['counts']) for e in S['alive'].values()
                   if e.owner != o and e.entity_type == 'troop' and e.card // 1000000 != 27 and math.hypot(e.x - x, e.y - y) <= r)

    def _presses(self, P, S):
        ps, ss = P['state'], S['state']
        for o in (0, 1):
            for a0, a1 in zip(ps.players[o].abilities, ss.players[o].abilities):
                if 'IceWizard' not in (a1.name or '') or a0.name != a1.name or S['tick'] - self.last_press[o] <= 60:
                    continue
                # the engine's own confirmation rule (engine._confirm_abilities)
                if (a0.charges >= 0 and 0 <= a1.charges < a0.charges) or a1.cooldown_ms > a0.cooldown_ms or (a1.button == 10 and a0.button != 10):
                    self.last_press[o] = S['tick']
                    units = set(a0.units) | set(a1.units)
                    iw = next((S['alive'].get(i) or P['alive'].get(i) for i in units if i in S['alive'] or i in P['alive']), None)
                    self.presses.append(dict(o=o, t=S['tick'], units=units, booked=False,
                                             fallback=self._enemy_value(S, o, iw.x, iw.y, 5500) if iw is not None else 0.0))
        for p in self.presses:
            if not p['booked']:
                cube = next((e for i, e in S['alive'].items() if e.card == CUBE and e.owner == p['o'] and e.entity_type == 'troop'
                             and i not in P['alive'] and i not in p['units']), None)
                if cube is not None:
                    self._press_bucket(p, self._enemy_value(S, p['o'], cube.x, cube.y, 3500))

    def _press_bucket(self, p, v):
        p['booked'] = True
        b = 'press_good' if v >= 6 else 'press_mid' if v >= 2 else 'press_low'
        self.ev.append((p['o'], f"press.{b}.{phase(p['t'])}", 1.0))

    # ---- spells ------------------------------------------------------------------------------------------------------
    def _structs(self, S, o, inside):
        """{id: hp} of the other side's towers whose centre passes `inside(x, y)` (world units). Buildings are left out: their hp
        decays by itself, so every spell near one read as "damage" and never as a whiff (verifier 11-15); a building the spell
        kills still counts as value."""
        return {tid: hp for tid, hp in S['towers'].items() if self.start[tid][0] != o and inside(*self.tpos[tid])}

    def _open(self, S, played):
        for p in played:
            o, card, x, y, t = p['owner'], p['card'], p['x'], p['y'], p['tick']
            if card == RK:
                r = ROCKET_R + STRUCT_PAD
                self.rockets.append(dict(o=o, x=x, y=y, t=t, proj=None, impact=None,
                                         hp0=self._structs(S, o, lambda a, b: math.hypot(a - x, b - y) <= r)))
            elif card == LOG:
                lx, ly = rot(x, y, o)
                self.logs.append(dict(o=o, x=x, y=y, t=t, hp0=self._structs(S, o, lambda a, b: self._strip(a, b, o, lx, ly, STRUCT_PAD))))
            elif card == TOR:
                d0 = {i: math.hypot(e.x - x, e.y - y) for i, e in S['alive'].items() if e.owner != o and e.card // 1000000 != 27}
                self.tornados.append(dict(o=o, x=x, y=y, t=t, done=False, d0={i: d for i, d in d0.items() if d <= TORNADO_R}))

    @staticmethod
    def _strip(x, y, o, lx, ly, pad=0):
        bx, by = rot(x, y, o)
        return abs(bx - lx) <= LOG_HALF + pad and -pad <= by - ly <= LOG_LEN + pad

    def _damaged(self, S, hp0):
        return any((S['towers'].get(i, 0) if i in self.start else (S['alive'][i].hp if i in S['alive'] else 0)) < hp for i, hp in hp0.items())

    def _update(self, S, final):
        now = S['tick']
        for r in list(self.rockets):
            if r['impact'] is None:
                if r['proj'] is None:
                    bound = {q['proj'] for q in self.rockets}
                    free = sorted(S['rk'][r['o']] - bound)
                    if free:
                        r['proj'] = free[0]
                    elif now > r['t'] + 100 or final:
                        r['impact'] = r['t'] if not final else now
                        self._note(r['o'], 'diag.rocket_noproj', 1.0)
                elif r['proj'] not in S['rk'][r['o']]:
                    r['impact'] = now
                if final and r['impact'] is None:
                    r['impact'] = now
            if r['impact'] is not None and (final or now >= max(r['impact'] + 20, r['t'] + 40)):
                self.rockets.remove(r)
                self._rocket(r, S)
        for g in list(self.logs):
            if final or now >= g['t'] + 30:
                self.logs.remove(g)
                self._log(g, S)
        for q in self.tornados:
            if not q['done'] and (final or now >= q['t'] + 25):
                q['done'] = True
                ph, half = phase(q['t']), 'own' if rot(q['x'], q['y'], q['o'])[1] < 16000 else 'their'
                for i, d in q['d0'].items():
                    e = S['alive'].get(i)
                    if e is not None and d - math.hypot(e.x - q['x'], e.y - q['y']) >= 1000:
                        self.ev.append((q['o'], f'spell.spell_value.tornado.{self._cls(e)}.{ph}.{half}', 1.0))
        if final:
            for p in self.presses:
                self._close_press(p)
            self.presses = []
        else:
            for p in [p for p in self.presses if now >= p['t'] + 40]:
                self.presses.remove(p)
                self._close_press(p)

    def _close_press(self, p):
        if not p['booked']:  # no cube seen: the enemy value within 5.5 tiles of our Ice Wizard at the landing
            self._press_bucket(p, p['fallback'])
        if self.freeze_seen[p['o']] <= p['t']:
            self.ev.append((p['o'], f"press.press_nothing.{phase(p['t'])}", 1.0))

    def _kills(self, o, t0, t1, inside, spell, ph, half):
        """(value of the other side's bodies that died in [t0, t1] where `inside`, troops only); each death goes to one spell."""
        total = troops = 0.0
        for d in self.deaths:
            e = d[1]
            if t0 <= d[0] <= t1 and e.owner != o and inside(e.x, e.y):
                total += d[2]
                if e.card // 1000000 != 27:
                    troops += d[2]
                if not d[3]:
                    d[3] = True
                    self.ev.append((o, f'spell.spell_value.{spell}.{self._cls(e)}.{ph}.{half}', d[2]))
        return total, troops

    def _rocket(self, r, S):
        o, x, y = r['o'], r['x'], r['y']
        ph, half = phase(r['t']), 'own' if rot(x, y, o)[1] < 16000 else 'their'
        total, troops = self._kills(o, r['impact'], r['impact'] + 20, lambda a, b: math.hypot(a - x, b - y) <= ROCKET_R, 'rocket', ph, half)
        if total == 0 and not self._damaged(S, r['hp0']):
            self.ev.append((o, f'spell.spell_whiff.rocket.{ph}.{half}', 1.0))
        if any(q['o'] == o and -24 <= q['t'] - r['t'] <= 40 and math.hypot(q['x'] - x, q['y'] - y) <= 3000 for q in self.tornados):
            tw = 'tower' if any(self.start[tid][0] != o and S['towers'].get(tid, 0) > 0 and
                                math.hypot(self.tpos[tid][0] - x, self.tpos[tid][1] - y) <= ROCKET_R + STRUCT_PAD for tid in self.start) else 'notower'
            self.ev.append((o, f'combo.combo_n.{tw}.{half}.{ph}', 1.0))
            if troops:
                self.ev.append((o, f'combo.combo_rt.{tw}.{half}.{ph}', troops))

    def _log(self, g, S):
        o = g['o']
        lx, ly = rot(g['x'], g['y'], o)
        ph, half = phase(g['t']), 'own' if ly < 16000 else 'their'
        total, _ = self._kills(o, g['t'], g['t'] + 30, lambda a, b: self._strip(a, b, o, lx, ly), 'log', ph, half)
        if total == 0 and not self._damaged(S, g['hp0']):
            self.ev.append((o, f'spell.spell_whiff.log.{ph}.{half}', 1.0))

    # ---- booking -----------------------------------------------------------------------------------------------------
    def _book(self):
        out = {o: 0.0 for o in self.seats}
        for ow, key, v in self.ev:
            m, own_only = self._w(key)
            for o in self.seats:
                if ow == o:
                    self.rwn[o][key] += v
                    if m:
                        self.rw[o][key] += m * v
                        out[o] += m * v
                elif not own_only:
                    self.rwn[o]['vs.' + key] += v
                    if m:
                        self.rw[o][key] -= m * v
                        out[o] -= m * v
        self.ev = []
        return out

    def finish(self, state):
        S = self.prev if self.prev['state'] is state else self._sum(state)
        self._update(S, True)
        out = self._book()
        T = self.t.get('terminal', {})
        wm, wc = T.get('margin', 0.2), T.get('crowns', 0.1)
        draw00 = state.result not in (0, 1) and tuple(state.crowns) == (0, 0)
        left = [sum(S['towers'][tid] / max(full, 1) for tid, (ow, full, _) in self.start.items() if ow == side and tid in S['towers'])
                for side in (0, 1)]
        for o in self.seats:
            mg, cd = (left[o] - left[1 - o]) / 3, S['crowns'][o] - S['crowns'][1 - o]  # engine.margin; crowns for minus against
            a, b = (0.0, 0.0) if draw00 else (wm * mg, wc * cd)
            rw, rwn = self.rw[o], self.rwn[o]
            rw['terminal.margin'] += a
            rw['terminal.crowns'] += b
            rwn['terminal.margin'] = mg
            rwn['terminal.crowns'] = cd
            out[o] += a + b
            rwn['book.crowns_taken'], rwn['book.crowns_conceded'] = S['crowns'][o], S['crowns'][1 - o]
            rwn['book.draw'], rwn['book.ticks'] = float(state.result not in (0, 1)), S['tick']
            for k, v1, v0 in zip(('towers', 'units', 'bank'), self._parts(S, o), self._parts(self.first, o)):
                rwn['ledger.' + k] = v1 - v0
        return out

    def totals(self, seat):
        return ({k: v for k, v in self.rw[seat].items() if v}, {k: v for k, v in self.rwn[seat].items() if v})


# ---- self-check (hand-built states, no engine) ---------------------------------------------------------------------------
def selfcheck():
    from types import SimpleNamespace as N
    A, A2, B, K = 26000101, 26000103, 26000102, 26000000  # two 5-elixir test cards (single body), a 4-elixir one; Knight (3)
    costs = {A: 5, A2: 5, B: 4, K: 3, RK: 6, LOG: 2, TOR: 3}
    PF, KF = 3052, 4824
    TW = [(5000000, 0, 9000, 3000, KF), (5000001, 0, 3500, 6500, PF), (5000002, 0, 14500, 6500, PF),
          (5000003, 1, 9000, 29000, KF), (5000004, 1, 3500, 25500, PF), (5000005, 1, 14500, 25500, PF)]

    def towers(hp=None):
        hp = hp or {}
        return [N(id=i, owner=o, card=-1, x=x, y=y, hp=hp.get(i, f), max_hp=f, target_id=None, entity_type='building')
                for i, o, x, y, f in TW if hp.get(i, f) is not None]

    def unit(i, o, card, x, y, hp, mx=None, tg=None, kind='troop'):
        return N(id=i, owner=o, card=card, x=x, y=y, hp=hp, max_hp=mx or hp, target_id=tg, entity_type=kind)

    def ab(cool=0, button=2, units=()):
        return N(name='IceWizardHero_ability', units=tuple(units), charges=-1, cooldown_ms=cool, button=button)

    def st(tick, ents=(), el=(50000, 50000), crowns=(0, 0), result=None, hp=None, abil=((), ()), hand=((), ())):
        pl = [N(elixir=el[o], hand=[N(card=c, cost=costs.get(c, 3)) for c in hand[o]], abilities=list(abil[o]) or [ab(), ab()][:0])
              for o in (0, 1)]
        return N(tick=tick, result=result, crowns=crowns, players=pl, entities=towers(hp) + list(ents))

    def start_of(s):
        return {e.id: (e.owner, e.hp, e.x == 9000) for e in s.entities if e.card == -1}

    SK, XB = 26000010, XBOW
    costs.update({SK: 1, XB: 6})
    base = dict(elixir=0.05, ledger=dict(weight=1.0, own_tower=2.0, rate=0.025), terminal=dict(margin=0.2, crowns=0.1),
                families={f: 1.0 for f in ('press', 'combo', 'spell', 'xbow', 'defence', 'tempo')},
                terms={'press_freeze': dict(weight=0.1)}, deploy={str(SK): 3})
    ones = dict(base, default_term_weight=1.0, terms={})
    R_ = 0.025
    s0 = st(0)
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    assert T.first['phi'] == [0.0, 0.0], T.first['phi']
    print('1 symmetric position: Phi =', T.first['phi'])

    def change(ents0, el0, ents1, el1, seat=0):
        a = st(0, ents0, el=el0)
        T = Tracker(base, (0, 1), start_of(s0), costs, a)
        return T.step(a, st(5, ents1, el=el1), None, [])[seat]
    # 2 deployment neutrality: our card lands at full hp, its cost leaves the bank
    kn = change([], (50000, 50000), [unit(9001, 0, K, 9000, 10000, 1766)], (20000, 50000))
    sk = change([], (50000, 50000), [unit(9010 + i, 0, SK, 9000 + 300 * i, 10000, 81) for i in range(3)], (40000, 50000))
    xb = change([], (70000, 50000), [unit(9020, 0, XB, 9000, 12000, 1300, kind='troop')], (10000, 50000))
    print(f'2 deployment: Knight (3, one body) {kn:+.2e}; Skeletons (1, three bodies) {sk:+.2e}; X-Bow (6, a building) {xb:+.2e}')
    assert abs(kn) < 1e-12 and abs(sk) < 1e-12 and abs(xb) < 1e-12
    # 2b results move it: a building's decay, our unit dying, an enemy unit killed, a spell
    xd = change([unit(9020, 0, XB, 9000, 12000, 1300)], (50000, 50000), [unit(9020, 0, XB, 9000, 12000, 650, mx=1300)], (50000, 50000))
    die = change([unit(9001, 0, K, 9000, 10000, 883, mx=1766)], (50000, 50000), [], (50000, 50000))
    kill = change([unit(9101, 1, B, 9000, 20000, 400, mx=1000)], (50000, 50000), [], (50000, 50000))
    sp = change([unit(9101, 1, B, 9000, 20000, 1000)], (60000, 50000), [], (0, 50000))
    print(f'2b X-Bow at half hp (decay) {xd:+.4f} (= -3 x rate); our Knight dies at half hp {die:+.4f} (-1.5 x rate); an enemy '
          f'4-elixir unit killed at 40% {kill:+.4f} (+1.6 x rate); Rocket (6) kills a full 4-elixir unit {sp:+.4f} ((4 - 6) x rate)')
    assert abs(xd + 3 * R_) < 1e-12 and abs(die + 1.5 * R_) < 1e-12 and abs(kill - 1.6 * R_) < 1e-12 and abs(sp + 2 * R_) < 1e-12
    # 2c zero-sum except the own-tower weight; telescoping
    mess = st(0, [unit(9001, 0, K, 9000, 10000, 500, mx=1766), unit(9101, 1, B, 9000, 20000, 300, mx=1000)], el=(37000, 81000),
              hp={5000001: 1200, 5000005: 2500}, crowns=(1, 0))
    T1 = Tracker(dict(base, ledger=dict(weight=1.0, own_tower=1.0, rate=0.025)), (0, 1), start_of(s0), costs, mess)
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    prev, tot = s0, 0.0
    for k, s in enumerate([st(5, [unit(9001, 0, K, 9000, 10000, 1766)], el=(20000, 50000)), mess, st(15, el=(90000, 10000))]):
        tot += T.step(prev, s, None, [])[0]
        prev = s
    print(f'2c own_tower 1: Phi0 + Phi1 = {sum(T1.first["phi"]):+.1e}; ledger sum over 3 decisions {tot:+.6f} = '
          f'Phi(end) - Phi(start) {T.prev["phi"][0] - T.first["phi"][0]:+.6f}')
    assert abs(sum(T1.first['phi'])) < 1e-12 and abs(tot - (T.prev['phi'][0] - T.first['phi'][0])) < 1e-12
    # 2e forms: an evolved card's body from the "cards" table; a hero's bodies (one card id): the carrier holds the cost, its
    # attachment and the press's ice cube nothing
    HW, EV = 203000023, 13000102
    costs[26000023] = 3
    tb = dict(base, cards={str(EV): [4, 1], '27000008': [6, 1]})

    def change2(ents0, el0, ab0, ents1, el1, ab1):
        a = st(0, ents0, el=el0, abil=((ab0, ab()), (ab(), ab())))
        T = Tracker(tb, (0, 1), start_of(s0), costs, a)
        return T.step(a, st(5, ents1, el=el1, abil=((ab1, ab()), (ab(), ab()))), None, [])[0]
    hero = [unit(9030, 0, HW, 9000, 9000, 1100), unit(9031, 0, HW, 9000, 9000, 1100)]
    hw = change2([], (50000, 50000), ab(), hero, (20000, 50000), ab(0, 2, (9030,)))
    cube = change2(hero, (50000, 50000), ab(0, 2, (9030,)), hero + [unit(9032, 0, HW, 9000, 14000, 425)], (30000, 50000), ab(20000, 8, (9030,)))
    ev = change2([], (50000, 50000), ab(), [unit(9040, 0, EV, 9000, 9000, 1889)], (10000, 50000), ab())
    T = Tracker(tb, (0, 1), start_of(s0), costs, s0)
    print(f'2e Hero Ice Wizard lands (2 bodies, card 203000023) {hw:+.2e}; its press (2 elixir) makes an ice cube {cube:+.4f} '
          f'(= -2 x rate); evolved Tesla 13000102 lands {ev:+.2e} (cards table: {T._bval(EV)}); X-Bow body {T._bval(XB)}')
    assert abs(hw) < 1e-12 and abs(cube + 2 * R_) < 1e-12 and T._bval(EV) == 4.0 and T._bval(XB) == 6.0
    ev = change2([], (50000, 50000), ab(), [unit(9040, 0, EV, 9000, 9000, 1889)], (10000, 50000), ab())
    assert abs(ev) < 1e-12, ev
    try:
        Tracker(dict(base, ledger=dict(weight=1.0, own_tower=2.0, material=0.6, bank=1.0)), (0, 1), start_of(s0), costs, s0)
        raise AssertionError('a v1 ledger table was accepted')
    except ValueError as err:
        print('2d a v1 table is refused:', err)
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    us = T.step(s0, st(5, hp={5000001: PF - 500}), None, [])[0]
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    them = T.step(s0, st(5, hp={5000004: PF - 500}), None, [])[0]
    print(f'3 500 hp off our princess {us:+.5f}, off theirs {them:+.5f}')
    assert abs(us + 2 * them) < 1e-12 and them > 0

    # 4 a frozen clump of 10 elixir (two 5-elixir bodies at our left princess, attacking it) for 4 s, then 2 s unfrozen
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    prev = s0
    fz = dict(globalId=FREEZE, sourceOwner=0, sourceObjectId=3000002, remainingMs=999000)
    for k in range(1, 26):
        s = st(5 * k, [unit(9101, 1, A, 3500, 9500, 2000, tg=5000001), unit(9102, 1, A2, 3900, 9600, 2000, tg=5000001)])
        rec = dict(tick=prev.tick, units=[dict(nativeObjectId=i, buffs=[fz] if 2 <= k <= 17 else []) for i in (9101, 9102)])
        T.step(prev, s, rec, [])
        prev = s
        if k == 17:
            at_end = dict(T.rw[0])
    want = 10 * 4 * 0.1 * 0.05 * 1.0
    got = T.rw[0]['press.press_freeze.p1.tower.other']
    print(f'4 frozen 10 elixir x 4 s: paid {got:.6f} (want {want:.6f}), seat 1 {T.rw[1]["press.press_freeze.p1.tower.other"]:+.6f}, '
          f'after the buff ended unchanged: {dict(T.rw[0]) == at_end}')
    assert abs(got - want) < 1e-12 and abs(T.rw[1]['press.press_freeze.p1.tower.other'] + want) < 1e-12 and dict(T.rw[0]) == at_end
    assert T.rwn[0]['press.freeze_raw'] == 40.0, T.rwn[0]['press.freeze_raw']
    # 4b the lead's weights: a frozen body attacking nothing that loses hp pays 0.5, one that loses none pays 0 (both in freeze_raw)
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    prev = s0
    for k in range(1, 6):
        s = st(5 * k, [unit(9111, 1, A, 9000, 14000, 2000 - 100 * k, mx=2000), unit(9112, 1, A2, 3000, 14000, 2000)])
        rec = dict(tick=prev.tick, units=[dict(nativeObjectId=i, buffs=[fz]) for i in (9111, 9112)])
        T.step(prev, s, rec, [])
        prev = s
    kz, raw = T.rwn[0].get('press.press_freeze.p1.killzone.other'), T.rwn[0]['press.freeze_raw']
    print(f'4b no target, 4 frozen decisions: the 5-elixir body losing hp -> killzone {kz} elixir-s (x 0.5), the one losing none '
          f'-> nothing; freeze_raw {raw} (both, unweighted)')
    assert kz == 4 * 0.25 * 5 * 0.5 and raw == 4 * 2 * 0.25 * 5 and len([k for k in T.rwn[0] if 'press_freeze' in k]) == 1
    # 4c the engine empties target_id while frozen: a body whose last target was our tower still pays 1.0; two live copies of
    # a single-body card are two full 5-elixir bodies
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    prev = s0
    for k in range(1, 7):
        tg = 5000001 if k <= 2 else None
        s = st(5 * k, [unit(9121, 1, A, 3500, 9500, 2000, tg=tg), unit(9122, 1, A, 3600, 9500, 2000, tg=tg)])
        rec = dict(tick=prev.tick, units=[dict(nativeObjectId=i, buffs=[fz] if k >= 4 else []) for i in (9121, 9122)])
        T.step(prev, s, rec, [])
        prev = s
    tw = T.rwn[0].get('press.press_freeze.p1.tower.other')
    print(f'4c frozen with target None, last target our princess: tower cell {tw} elixir-s (3 decisions x 2 bodies x 5 x 0.25)')
    assert tw == 3 * 2 * 5 * 0.25 and T.rwn[0]['press.freeze_raw'] == tw
    # 4d costs: a hero / evolved form falls back to its base card (26000000 + id % 1e6), an unknown card to 3
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    assert T._cost(203000101) == (5, False) and T._cost(13000102) == (4, False) and T._cost(13000999) == (3, True)
    print('4d cost fallback: 203000101 ->', T._cost(203000101), '13000102 ->', T._cost(13000102), '13000999 ->', T._cost(13000999))
    # 12 the table loader: a missing / broken file never starts a run; a broken new version keeps the previous good table
    import tempfile
    d = tempfile.mkdtemp()
    p = os.path.join(d, 'rewards.json')
    for bad, why in ((None, 'missing'), ('[1, 2]', 'not an object'), ('{"terms": {"press_freeze": 0.1}}', 'bare number term'),
                     ('{"terms": {"press_freeze": {"weight": null}}}', 'null weight'), ('{"ledger": {"weight": "x"}}', 'string')):
        if bad is not None:
            open(p, 'w').write(bad)
        try:
            load(p)
            raise AssertionError(f'{why}: loaded')
        except ValueError as err:
            assert p in str(err), err
    open(p, 'w').write(json.dumps(base))
    good = load(p)
    open(p, 'w').write('{"terms": {"press_freeze": "0.1"}}')
    os.utime(p, ns=(1, 1))
    assert load(p) is good
    os.remove(p)
    assert load(p) is good
    open(p, 'w').write(json.dumps(dict(base, terms={'press_freeze': dict(weight=0.2), 'no_such_term': dict(weight=1.0)})))
    os.utime(p, ns=(2, 2))
    assert load(p)['terms']['press_freeze']['weight'] == 0.2 and 'no_such_term' in _UNKNOWN
    print('12 table loader: 5 broken first loads raise naming the file; a broken / missing new version keeps the good table; '
          'unknown term reported')
    # 10 a ~4M-hp entity is left out of the ledger and counted once per game; 11 a jump over 3 tower units is clamped
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    huge = unit(9401, 1, 0, 9000, 16000, 4090000)
    d10 = T.step(s0, st(5, [huge]), None, [])[0]
    T.step(T.prev['state'], st(10, [huge]), None, [])
    print('10 huge entity: ledger change', d10, 'book.huge_entity', T.rwn[0]['book.huge_entity'])
    assert d10 == 0.0 and T.rwn[0]['book.huge_entity'] == 1 and T.rwn[1]['book.huge_entity'] == 1
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    d11 = T.step(s0, st(5, hp={5000001: None, 5000002: None}, crowns=(0, 2)), None, [])
    print('11 two of our towers fall in one decision: ledger', d11, 'clamps', T.rwn[0]['book.ledger_clamp'], T.rwn[1].get('book.ledger_clamp'))
    assert d11[0] == -3.0 and d11[1] == 3.0 and T.rwn[0]['book.ledger_clamp'] == 1

    # 5 a press that freezes nobody
    iw = unit(9201, 0, 26000023, 9000, 9000, 700)
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    prev = st(0, [iw], abil=((ab(0, 2, (9201,)), ab()), (ab(), ab())))
    T.first = T.prev = T._sum(prev)
    for k in range(1, 12):
        s = st(5 * k, [iw], abil=((ab(20000 - 250 * k, 8, (9201,)), ab()), (ab(), ab())))
        T.step(prev, s, dict(tick=prev.tick, units=[]), [])
        prev = s
    print('5 press on nothing: press_nothing', T.rwn[0].get('press.press_nothing.p1'), 'press_low', T.rwn[0].get('press.press_low.p1'))
    assert T.rwn[0].get('press.press_nothing.p1') == 1 and T.rwn[0].get('press.press_low.p1') == 1 and 'press.press_nothing.p1' not in T.rw[0]

    # 6 Rocket + Tornado on a 4-elixir body; 7 a Rocket on nothing
    def rocket_game(table, body=True, x=9000, y=20000):
        T = Tracker(table, (0, 1), start_of(s0), costs, s0)
        prev = s0
        for k in range(1, 40):
            t = 5 * k
            ents = [unit(9301, 1, B, x, y + 500, 1000)] if body and t < 135 else []
            if 105 <= t < 135:
                ents.append(unit(4000001, 0, RK, x, y - 2000, None, kind='projectile'))
            played = [dict(owner=0, card=RK, x=x, y=y, tick=t)] if t == 100 else [dict(owner=0, card=TOR, x=x + 300, y=y, tick=t)] if t == 110 and body else []
            s = st(t, ents)
            T.step(prev, s, dict(tick=prev.tick, units=[]), played)
            prev = s
        return T
    T = rocket_game(base)
    print('6 combo: combo_rt', T.rwn[0].get('combo.combo_rt.notower.their.p1'), 'combo_n', T.rwn[0].get('combo.combo_n.notower.their.p1'),
          'rocket value', T.rwn[0].get('spell.spell_value.rocket.support.p1.their'), 'whiff', T.rwn[0].get('spell.spell_whiff.rocket.p1.their'))
    assert T.rwn[0].get('combo.combo_rt.notower.their.p1') == 4 and T.rwn[0].get('combo.combo_n.notower.their.p1') == 1
    assert T.rwn[0].get('spell.spell_value.rocket.support.p1.their') == 4 and 'spell.spell_whiff.rocket.p1.their' not in T.rwn[0]
    for _ in range(3):  # booked once: more decisions add nothing
        s = st(T.prev['tick'] + 5)
        T.step(T.prev['state'], s, dict(tick=s.tick - 5, units=[]), [])
    assert T.rwn[0].get('combo.combo_rt.notower.their.p1') == 4 and T.rwn[0].get('spell.spell_value.rocket.support.p1.their') == 4
    T = rocket_game(base, body=False)
    print('7 Rocket on nothing: spell_whiff', T.rwn[0].get('spell.spell_whiff.rocket.p1.their'))
    assert T.rwn[0].get('spell.spell_whiff.rocket.p1.their') == 1

    # 8 every weight 1: the two seats' layer-2 and terminal rewards sum to 0, term by term (own-only terms excepted)
    T = rocket_game(ones)
    fin_state = st(400, hp={5000002: 1000, 5000004: 2000}, crowns=(1, 0), result=0)
    T.step(T.prev['state'], fin_state, dict(tick=200, units=[]), [])
    T.finish(fin_state)
    bad = {k: T.rw[0].get(k, 0) + T.rw[1].get(k, 0) for k in set(T.rw[0]) | set(T.rw[1])
           if k != 'ledger' and not own_only(k) and T.rw[0].get(k, 0) + T.rw[1].get(k, 0) != 0}
    n = sum(1 for k in T.rw[0] if k != 'ledger')
    print(f'8 all weights 1: {n} weighted keys on seat 0; non-zero two-seat sums: {bad}')
    assert not bad and n >= 3
    # 9 a 0-0 draw pays 0 at the end, even with tower damage on one side
    T = Tracker(base, (0, 1), start_of(s0), costs, s0)
    draw = st(7200, hp={5000001: 100})
    T.step(s0, draw, None, [])
    f = T.finish(draw)
    print('9 0-0 draw terminal:', f, 'margin', T.rwn[0]['terminal.margin'])
    assert f == {0: 0.0, 1: 0.0} and T.rwn[0]['terminal.margin'] != 0
    print('rewards selfcheck: ALL OK')


if __name__ == '__main__':
    selfcheck()
