"""lead 11-13: follow-up to duel_walk.py (read-only). In a duel each player's card list has 32 entries (4 decks) and the reader
demands 8. Which 8 belong to the battle on screen? Dumps, per owner, the 32 card ids + form flags in order (entry -> +0x10 ->
+0x40 = card id; entry+0x1c = form), the owner object's first 0x60 bytes as int32, and per player object the int32 words at
+0x230..+0x2a0 and +0x2c8..+0x2e8 (deck-related fields the reader already reads live there), so the selected deck's index or
offset can be matched against the hand on screen.
    icebow/.venv/Scripts/python.exe scratchpad/gauntlet/L74/clapha/live_v80/duel_walk2.py"""
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / 'L68' / 'live_reader')]
import brain_v80 as B  # noqa: E402
import live_play as LP  # noqa: E402

cfg = B.local_config()
sh = lambda c, t=30: subprocess.run(LP.ADB + ['shell', c], capture_output=True, text=True, env=LP.ENV, timeout=t).stdout  # noqa: E731
pid = sh('pidof com.supercell.clashroyale').split()[0]
frames = [json.loads(x) for x in sh(f"CLAPHA_LIBG_SHIFT={cfg['libg_shift']} {cfg['binary']} {pid} {B.INTERVAL_MS} {LP.RVA} {LP.ROOT_CTX} --unified 3").splitlines() if x.startswith('{')]
chain = frames[-1]['chain']
battle = int(chain['battle'], 16)
if not battle:
    sys.exit('no battle object right now')
U = lambda p: p & 0x00FFFFFFFFFFFFFF  # noqa: E731


def mem(addr, n):
    out = sh(f"dd if=/proc/{pid}/mem bs=1 skip={U(addr)} count={n} 2>/dev/null | od -An -v -tx1")
    raw = bytes(int(b, 16) for b in out.split())
    return raw if len(raw) == n else None


def q(addr):
    r = mem(addr, 8)
    return U(struct.unpack('<Q', r)[0]) if r else 0


def ints(addr, n):
    r = mem(addr, 4 * n)
    return list(struct.unpack(f'<{n}i', r)) if r else None


print('battle tick', ints(battle + 0x60, 1))
ps = q(battle + 0xA8)
players = [U(x) for x in struct.unpack('<2Q', mem(ps + 0xE0, 16))]
for n, p in enumerate(players):
    hand = ints(q(p + 0x210), 4)
    cyc = ints(q(p + 0x220), 4)
    print(f'player {n}: hand idx {hand} cycle idx {cyc}')
    print(f'   +0x230..+0x2a0:', ints(p + 0x230, 28))
    print(f'   +0x2c8..+0x2e8:', ints(p + 0x2c8, 8))
root = q(q(players[0] + 0x10) + 0x98)
for k in range(2):
    owner = q(root + 0x88 + 8 * k)
    entries, count = q(owner + 0x20), ints(owner + 0x2c, 1)[0]
    table = mem(entries, 8 * count) if entries and 0 < count <= 64 else None
    cards = []
    for e in (struct.unpack(f'<{count}Q', table) if table else ()):
        e = U(e)
        raw = mem(e, 0x20) if e else None
        if not raw:
            cards.append(None)
            continue
        data = U(struct.unpack('<Q', raw[0x10:0x18])[0])
        level, form = struct.unpack('<2i', raw[0x18:0x20])
        cid = ints(data + 0x40, 1)
        cards.append((cid[0] if cid else None, level, form))
    print(f'owner[{k}] {owner:#x}: {count} entries; owner words +0x00..+0x60: {ints(owner, 24)}')
    for d in range(0, len(cards), 8):
        print(f'   entries {d:2d}-{d + 7:2d}:', cards[d:d + 8])
