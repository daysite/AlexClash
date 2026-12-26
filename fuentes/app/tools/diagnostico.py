"""RAID SDK -- client diagnostic: which emulator / adb / game / root the bot sees. Writes diagnostico.txt next to the install.

Context: usermode Python, read-only queries (adb devices, pm list, dumpsys, getprop, su -c id); changes nothing.
Usage: icebow\\.venv\\Scripts\\python.exe tools\\diagnostico.py   (Diagnostico.bat)
"""
from __future__ import annotations

import io
import json
import platform
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import dispositivo  # noqa: E402

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OUT = REPO / "diagnostico.txt"


def run(args: list[str], timeout: float = 15) -> str:
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, creationflags=NOWIN,
                           encoding="utf-8", errors="replace")
        return (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"<{e.__class__.__name__}>"


def main() -> int:
    buf = io.StringIO()
    with redirect_stdout(buf):
        print("== RAID SDK diagnostico ==")
        print("Windows:", platform.platform())
        try:
            reader = json.loads((REPO / "icebow/data/reader_172612006/v80/reader.json").read_text(encoding="utf-8"))
            print("Version del juego que necesita el bot:", reader.get("build"))
        except (OSError, ValueError) as e:
            print("reader.json:", e)
        print("\n== emuladores abiertos (adb al lado) ==")
        for a in dict.fromkeys(dispositivo.adb_de_procesos()):
            print("  ", a)
        adbs = dispositivo.candidatos_adb()
        print("\n== adb encontrados ==")
        for a in adbs:
            print("  ", a)
        for a in adbs:
            print(f"\n== {a} devices ==")
            print(run([a, "devices", "-l"]))
        print("\n== deteccion ==")
        try:
            exe, serial = dispositivo.detectar(forzar=True, verbose=True)
        except SystemExit as e:
            print("FALLO:", e)
            exe = serial = None
        if serial:
            sh = lambda c: run([exe, "-s", serial, "shell", c])  # noqa: E731
            print("USANDO:", serial, "con", exe)
            print("\n== juego ==")
            print(sh("pm list packages | grep -i supercell"))
            print(sh("dumpsys package com.supercell.clashroyale | grep -m2 -E 'versionCode|versionName'"))
            print("abierto (pid):", sh("pidof com.supercell.clashroyale") or "no")
            print("\n== android ==")
            print("abi:", sh("getprop ro.product.cpu.abi"), "| android:", sh("getprop ro.build.version.release"),
                  "| boot:", sh("getprop sys.boot_completed"))
            print("\n== root ==")
            print("adb root:", run([exe, "-s", serial, "root"]))
            print("su -c id:", sh("su -c id"))
            print("id:", sh("id"))
    text = buf.getvalue()
    for secret in ("cr_api_token", "webhook"):
        assert secret not in text
    OUT.write_text(text, encoding="utf-8")
    print(text)
    print(f"\nGuardado en: {OUT}\nMandalo por ticket en Discord.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
