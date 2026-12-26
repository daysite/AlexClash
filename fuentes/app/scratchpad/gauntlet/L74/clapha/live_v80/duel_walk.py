"""lead 11-13: read-only walk of the two players' state in the battle on screen, with the offsets live_sampler_tbi.c uses, to
see WHICH of the reader's checks a duel battle violates (the reader says players_unresolved there). Taps nothing.
Steps: one second of the reader gives the chain (battle address); then /proc/PID/mem is read with dd for: battle+0xA8 ->
player_state; player_state+0xE0 -> the two player objects; per player the fields read_player() checks (hand capacity / size,
cycle capacity / size, deck count at +0x230, hand and cycle indices) and what read_visible_deck() checks (avatar count at
root+0x60, the owner's card-list length at owner+0x2c: the reader demands exactly 8).
    icebow/.venv/Scripts/python.exe scratchpad/gauntlet/L74/clapha/live_v80/duel_walk.py"""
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
sh = lambda c, t=20: subprocess.run(LP.ADB + ['shell', c], capture_output=True, text=True, env=LP.ENV, timeout=t).stdout  # noqa: E731
pid = sh('pidof com.supercell.clashroyale').split()[0]
frame_cmd = f"CLAPHA_LIBG_SHIFT={cfg['libg_shift']} {cfg['binary']} {pid} {B.INTERVAL_MS} {LP.RVA} {LP.ROOT_CTX} --unified 3"
frames = [json.loads(x) for x in sh(frame_cmd).splitlines() if x.startswith('{')]
chain = frames[-1]['chain']
print('reader:', {k: frames[-1].get(k) for k in ('battle_active', 'failure', 'game_tick')}, {k: chain[k] for k in ('root', 'context', 'battle')})
battle = int(chain['battle'], 16)
if not battle:
    sys.exit('no battle object right now')
UNTAG = lambda p: p & 0x00FFFFFFFFFFFFFF  # noqa: E731


def mem(addr, n):
    out = sh(f"dd if=/proc/{pid}/mem bs=1 skip={UNTAG(addr)} count={n} 2>/dev/null | od -An -v -tx1")
    raw = bytes(int(b, 16) for b in out.split())
    return raw if len(raw) == n else None


def q(addr):
    r = mem(addr, 8)
    return UNTAG(struct.unpack('<Q', r)[0]) if r else 0


def i32(addr, n=1):
    r = mem(addr, 4 * n)
    return list(struct.unpack(f'<{n}i', r)) if r else None


print('battle tick', i32(battle + 0x60), '| battle+0x64 server tick', i32(battle + 0x64))
ps = q(battle + 0xA8)
print(f'player_state = *(battle+0xA8) = {ps:#x}')
if not ps:
    sys.exit('battle+0xA8 is null')
table = mem(ps + 0xE0, 16)
players = [UNTAG(x) for x in struct.unpack('<2Q', table)] if table else [0, 0]
print('player objects at player_state+0xE0:', [hex(p) for p in players])
for n, p in enumerate(players):
    if not p:
        print(f'player {n}: null')
        continue
    hand_vec, cyc_vec = q(p + 0x210), q(p + 0x220)
    hand_cap, hand_size = i32(p + 0x218)[0], i32(p + 0x21C)[0]
    cyc_cap, cyc_size = i32(p + 0x228)[0], i32(p + 0x22C)[0]
    deck_count = i32(p + 0x230)[0]
    elixir = i32(p + 0x2F8)[0]
    hand = i32(hand_vec, max(0, min(hand_size, 8))) if hand_vec and 0 < hand_size <= 8 else None
    cyc = i32(cyc_vec, max(0, min(cyc_size, 40))) if cyc_vec and 0 < cyc_size <= 40 else None
    print(f'player {n} @ {p:#x}: elixir_raw {elixir} | hand capacity {hand_cap} size {hand_size} -> {hand} | cycle capacity {cyc_cap} size {cyc_size} -> {cyc} | +0x230 deck count {deck_count}')
    print(f'   reader needs: hand capacity 4..8, hand size == 4, cycle capacity <= 8, every hand / cycle index < 8')
    ctx = q(p + 0x10)
    root = q(ctx + 0x98) if ctx else 0
    side = i32(p + 0x78)
    count = i32(root + 0x60) if root else None
    print(f'   visible deck: context {ctx:#x} root {root:#x} side {side} avatar count at root+0x60 {count} (reader needs 1..6)')
    if root and count and 1 <= count[0] <= 6:
        for k in range(count[0]):
            owner = q(root + 0x88 + 8 * k)
            print(f'   owner[{k}] {owner:#x}: card-list length at owner+0x2c = {i32(owner + 0x2c) if owner else None} (reader needs 8)')
