"""Placement search: candidate tiles for one card play, each tried in a forked copy of the native game, played `horizon`
ticks with no further plays, scored by tower damage (crowns + tower hp fractions, theirs minus ours) + `material` x
(our units' hp - theirs, in princess towers). Opponent plays the player can't see yet are taken out of the copies; the
opponent's hand never enters (nobody plays in a copy). Beat the plain policy 65.6% (gen-h v40, 26 Oct) and halved its
losses to the IL model; PPO's collectors label tiles with it (ppo.py "search_frac"). Linux (fork).
"""
import gc
import os
import pickle
import select
import signal
import time

from cr import observation as C
from cr.engine import KING_WEIGHT, PLAY_DELAY, Play, potential, tower_hp

DELAY = round(sum(PLAY_DELAY) / len(PLAY_DELAY))  # copies land plays at the mean delay (~22 ticks)


# L75 (11-16): the reward's king terms for the search score; see L75/patch_search_king.py. Unset = unchanged.
KING = tuple(float(v) for v in os.environ['SEARCH_KING'].split(',')) if os.environ.get('SEARCH_KING') else None
KING_SEAT = -1 if os.environ.get('SEARCH_KING_SEAT') == 'A' else None  # -1 = nobody until the arena names seat A


def _king_terms(state, start, owner):
    """potential(.., king_enemy, king_wake) - potential(..) of db_ggy4's engine: a king that has lost hp while both of
    its owner's princess towers stand is worth KING[1] to its owner, and its hp counts KING[0] for the attacker."""
    if KING is None or (KING_SEAT is not None and owner != KING_SEAT):
        return 0.0
    towers = tower_hp(state)
    up = [sum(1 for tid, (o, _, king) in start.items() if o == side and not king and tid in towers) for side in (0, 1)]
    fix = 0.0
    for tid, (o, full, king) in start.items():
        if king and up[o] == 2:
            frac = 1.0 - (towers[tid][1] / max(full, 1) if tid in towers else 0.0)
            if frac > 0:
                fix += KING[1] if o == owner else (KING[0] - KING_WEIGHT) * frac - KING[1]
    return fix


def score(state, start, owner, princess, material):
    mine = sum(e.hp for e in state.entities if e.card != -1 and e.hp and e.owner == owner)
    theirs = sum(e.hp for e in state.entities if e.card != -1 and e.hp and e.owner != owner)
    return potential(state, start, owner) + _king_terms(state, start, owner) + material * (mine - theirs) / princess


def princess_hp(start):
    """A princess tower's full hp, from tower_hp at the start (the material unit)."""
    return max(hp for _, hp, king in start.values() if not king)


def plays(owner, slot, cells):
    """Tile indices (in `owner`'s view) -> Plays of hand slot `slot`."""
    out = []
    for cell in cells:
        row, col = divmod(int(cell), C.W)
        out.append(Play(owner, slot, *C.rotate(col * 1000 + 500, row * 1000 + 500, owner)))
    return out


def _rollout(engine, play, owner, start, princess, horizon, material):
    now = engine.state.tick
    engine.pending[:] = [p for p in engine.pending if p['owner'] == owner or p['due'] - now <= C.OPP_VISIBLE]
    state = engine.step([play], 5, delay=DELAY).state
    # W64 (11-26): the same 5-tick steps as engine.step((), 5), without its Python State after each one (~1/4 of a
    # rollout's CPU): the end test is env._result() on the towers alone (what the State's `finalized` is built from), so
    # the loop stops at the same tick; the State is built once there. Skipped: only bookkeeping (played, expired,
    # ability receipts), which no score reads.
    env, ended = engine.env, state.finalized
    while env.tick() - now < horizon and not ended:
        for _ in range(5):
            if engine.pending:
                engine._release()
            env.step(1)
        ended = env._result()[1]
    if env.tick() != state.tick:
        state = engine._capture()
    return score(state, start, owner, princess, material)


_calls = [0]


def search(engine, candidates, owner, start, horizon=160, material=0.3, timeout=30):
    """Each candidate Play in its own forked child, all at once -> [score or None (failed / timed out)]."""
    if hasattr(engine, 'native_search'):  # night 49: the port engine searches its own battle copy (cr/port_engine.py)
        return engine.native_search(candidates, owner, start, horizon, material)
    princess = princess_hp(start)
    freeze = os.environ.get('SEARCH_GC_FREEZE') == '1'
    if freeze:
        _calls[0] += 1
        if _calls[0] % 50 == 0:
            gc.unfreeze()
            gc.collect()
        gc.freeze()
    kids = []
    for play in candidates:
        rd, wr = os.pipe()
        pid = os.fork()
        if pid == 0:
            if freeze:
                gc.disable()
            os.close(rd)
            try:
                res = _rollout(engine, play, owner, start, princess, horizon, material)
            except BaseException as e:  # noqa: BLE001
                res = repr(e)
            os.write(wr, pickle.dumps(res))
            os._exit(0)
        os.close(wr)
        kids.append((pid, rd))
    out, deadline = [], time.time() + timeout
    for pid, rd in kids:
        buf = b''
        while True:
            ready, _, _ = select.select([rd], [], [], max(0, deadline - time.time()))
            if not ready:
                os.kill(pid, signal.SIGKILL)
                break
            chunk = os.read(rd, 1 << 16)
            if not chunk:
                break
            buf += chunk
        os.close(rd)
        os.waitpid(pid, 0)
        res = pickle.loads(buf) if buf else None
        out.append(res if isinstance(res, float) else None)
    return out
