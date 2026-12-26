"""The opponent's hand and cycle as deck SLOTS (JIA-148, owner 12-03): what the live client can know of them, derived the same way
in live play (reader frames), training (the engine's match document and plays) and imitation (the converter's fitted match).

The client never holds the opponent's hand, cycle or deck (docs/re/commands-and-opponent-state.md). It does hold the battle seed
(frame `rng`, [battle+0xA0]) and the opponent's account low word; with them the start deal of deck SLOTS follows from the
setup draws and the Mersenne deal (the port's rng.rs / crforge BattleRandom + DeckShuffle; research tool
engine/random_sides/tools/deal.py, which this module is checked against). Each opponent play names its slot (live: packed word
bits 22-27 = slot + 1; engine and converter: the card's index in the deck). So the hand and cycle are known exactly by slot from
the first tick, and a slot's CARD once that slot has been played. The engine's true hand is never read here.

An Elixir Collector or Mirror (OmitFromStartingHand) the opponent has not played yet changes the deal and cannot be placed: every
placement of 0, 1 or 2 such cards (37 hypotheses) is dealt, and the plays rule hypotheses out (a play's slot not in that
hypothesis' hand; a slot known to hold such a card outside the hypothesis' set, or a slot known to hold another card inside it).
The first surviving hypothesis in HYPOTHESES' order (none first) gives the view; a position is `sure` when every survivor puts
the same slot there. No survivor (a mode with a forced starting card, a wrong seed): every position unknown and unsure.

Standalone on purpose (stdlib only): live loads this very file by path (brain_v80.py), training and the converter as cr.oppslots.
    python oppslots.py      self-check against fixed deals and a hand-simulated game"""

OMIT = frozenset((27000007, 28000006))   # Elixir Collector, Mirror: never in the starting hand
CHOICE_DRAWS = 2                         # setup draws before the two deck shuffles (deal.py check: 400 / 400 reference hands)
M32 = 0xffffffff
HYPOTHESES = ((),) + tuple((s,) for s in range(8)) + tuple((a, b) for a in range(8) for b in range(a + 1, 8))


def _s32(v):
    v &= M32
    return v - (1 << 32) if v & 0x80000000 else v


class _Rand:
    """The battle's xorshift (port rng.rs)."""

    def __init__(self, s):
        self.s = _s32(s)

    def next(self, rng):
        if rng < 1:
            return 0
        s = self.s or -1
        s = _s32(s ^ (s << 13))
        s ^= s >> 17
        s = _s32(s ^ (s << 5))
        self.s = s
        return (abs(s) & M32) % rng if s != -(1 << 31) else (1 << 31) % rng


class _Shuffle:
    """The deck shuffle's Mersenne twister (port rng.rs)."""

    def __init__(self, seed):
        w = [0] * 624
        w[0] = _s32(seed)
        for i in range(1, 624):
            p = w[i - 1]
            w[i] = _s32((p ^ (p >> 30)) * 0x6c078965 + 0x6c078965)
        self.w, self.i = w, 0

    def next(self, bound):
        w = self.w
        if self.i == 0:
            for i in range(624):
                nxt = w[0 if i == 623 else i + 1]
                far = w[i + 397 if i < 227 else i - 227]
                y = _s32((w[i] & 0x80000000) | (nxt & 0x7ffffffe))
                y = _s32(far ^ (y >> 1))
                w[i] = _s32(y ^ 0x9908b0df) if nxt & 1 else y
        y = w[self.i]
        y ^= y >> 11
        y = _s32(y ^ ((y << 7) & 0x9d2c5680))
        y = _s32(y ^ ((y << 15) & 0xefc60000))
        y ^= y >> 18
        y &= 0x7fffffff
        self.i = (self.i + 1) % 624
        return y % bound


def shuffle_seed(seed, word, side, choices=CHOICE_DRAWS):
    """The deck shuffle's seed of `side` (0 / 1): the battle's draws (choice draws, then one per side in side order) + its
    account low word."""
    r = _Rand(seed)
    for _ in range(choices):
        r.next(1)
    draws = [r.next(0x0fffffff) for _ in (0, 1)]
    return _s32(draws[side] + word)


def deal_order(shuffle, omit_slots=()):
    """The 8 deck slots in deal order (hand positions 0-3, then the cycle, next first) for a deck whose slots `omit_slots`
    hold the cards kept out of the starting hand."""
    rest = list(range(8))
    held = []
    for k in range(7, -1, -1):
        if rest[k] in omit_slots:
            held.append(rest.pop(k))
    g = _Shuffle(shuffle)
    order = []
    while rest and len(order) < 4:
        order.append(rest.pop(g.next(len(rest))))
    while held:
        rest.append(held.pop())
    while rest:
        order.append(rest.pop(g.next(len(rest))))
    return order


EMPTY = -1          # view(): the slot of a hand position waiting for its refill


def refill_ticks(tick):
    """The next-card cooldown set by a refill at `tick`: the Ladder timeline ("Default", 17.456.261204 battle_timelines.json)
    NextSpellCooldownMS 1000 / 500 / 350 ms for its NextSpellCooldownLength 120 / 120 / 60 s. The hand (port battle.rs
    Hand::refill, libg-exact by the parity census) counts it down 50 ms a tick; once it is out, the cycle's front fills the
    LOWEST empty hand position and the cooldown restarts. So a played position is refilled at its landing, or this many ticks
    after the previous refill if that is later (engine, n56 refill_rule.py: 2,038 / 2,038 plays)."""
    return 20 if tick < 2400 else 10 if tick < 4800 else 7


class OppSlots:
    """One battle's view of the opponent's hand and cycle by slot. update() takes the opponent's card plays that have LANDED, in
    landing order, as (landing tick, deck slot, card id); view(t) -> rows for hand positions 0-3 then the first 4 cycle positions
    (next first), each (slot, card id or None while that slot is unplayed, sure); a hand position waiting for its refill has
    slot EMPTY. `heroes`: the opponent's hero / champion cards named by their ability controllers (known from the start; their
    slots are not), set by the host."""

    def __init__(self, seed, word, side, choices=CHOICE_DRAWS):
        base = shuffle_seed(seed, word, side, choices)
        self.orders = [(h, deal_order(base, h)) for h in HYPOTHESES]
        self.heroes = ()
        self._restart()

    def _restart(self):
        self.alive = [[h, list(o[:4]), list(o[4:])] for h, o in self.orders]   # [omit set, hand, cycle]
        self.known, self.fed, self.dues, self.last_refill = {}, [], [], None   # dues: the refills' ticks, oldest first

    def _refill(self, t):
        """Move the cycle's front into every hand position whose refill is due by tick t (the same for every hypothesis)."""
        while self.dues and self.dues[0] <= t:
            self.dues.pop(0)
            for _, hand, cycle in self.alive:
                hand[hand.index(EMPTY)] = cycle.pop(0)

    def update(self, plays):
        """plays: every landed opponent card play so far as (tick, slot, card), in landing order. Only the new tail is applied; a
        list that does not extend the last one (a play recorded late, out of order) is replayed from the deal."""
        plays = list(plays)
        if plays[:len(self.fed)] != self.fed:
            self._restart()
        for tick, slot, card in plays[len(self.fed):]:
            if not 0 <= slot < 8:
                raise ValueError(f'deck slot out of range: {slot}')
            self._refill(tick - 1)   # refills due before this landing; one due on its tick runs after it (port: commands, then the hand)
            self.known.setdefault(slot, card)
            omit = card in OMIT
            self.alive = [hyp for hyp in self.alive if (slot in hyp[0]) == omit and slot in hyp[1]]
            if not self.alive:
                continue
            for _, hand, cycle in self.alive:
                hand[hand.index(slot)] = EMPTY
                cycle.append(slot)
            due = tick if self.last_refill is None else max(tick, self.last_refill + refill_ticks(self.last_refill))
            self.dues.append(due)
            self.last_refill = due
            self._refill(tick)
        self.fed = plays

    def view(self, t):
        self._refill(t)
        if not self.alive:
            return [(None, None, False)] * 8
        _, hand, cycle = self.alive[0]
        rows = []
        for pos, slot in enumerate(hand + cycle[:4]):
            sure = all((h + c[:4])[pos] == slot for _, h, c in self.alive)
            rows.append((slot, self.known.get(slot), sure))
        return rows


def _selfcheck():
    v = OppSlots(1, 2, 1)
    hand0, cycle0 = v.alive[0][1][:], v.alive[0][2][:]
    assert sorted(hand0 + cycle0) == list(range(8)) and len(v.alive) == len(HYPOTHESES) == 37
    rows = v.view(90)
    assert [r[0] for r in rows] == hand0 + cycle0 and all(r[1] is None for r in rows)
    # play hand position 2 (a plain card) at 100: refilled at once (no earlier refill); hypotheses that hold it out of the hand
    # or call it a Collector die
    s = hand0[2]
    v.update([(100, s, 26000000)])
    assert all(s not in h for h, _, _ in v.alive)
    rows = v.view(100)
    assert rows[2][0] == cycle0[0] and rows[7][0] == s and rows[7][1] == 26000000 and rows[7][2] is True
    # a second play 8 ticks later waits 12 ticks for its refill: empty, the cycle holds 5 (the view shows its first 4)
    s2 = rows[0][0]
    v.update([(100, s, 26000000), (108, s2, 26000001)])
    rows = v.view(108)
    assert rows[0][0] == EMPTY and [r[0] for r in rows[4:]] == cycle0[1:] + [s]
    assert v.view(119)[0][0] == EMPTY and v.view(120)[0][0] == cycle0[1]
    # incremental == from scratch; a list that does not extend the last one is replayed from the deal
    plays = [(100, s, 26000000), (108, s2, 26000001)]
    a, b = OppSlots(1, 2, 1), OppSlots(1, 2, 1)
    a.update(plays[:1])
    a.update(plays)
    b.update(plays)
    assert a.view(130) == b.view(130)
    a.update([(100, hand0[0], 26000003)])
    c = OppSlots(1, 2, 1)
    c.update([(100, hand0[0], 26000003)])
    assert a.view(130) == c.view(130) and a.known == c.known
    # a play from a slot no survivor has in hand kills every hypothesis: all unknown
    w = OppSlots(1, 2, 1)
    w.alive = [hyp for hyp in w.alive if hyp[0] == ()]
    w.update([(100, w.alive[0][2][3], 26000001)])
    assert w.view(100) == [(None, None, False)] * 8
    print('oppslots self-check ok')


if __name__ == '__main__':
    _selfcheck()
