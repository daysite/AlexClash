# RAID model-protection auto-arm: runs on every Python startup in this venv.
# Adds icebow/src to sys.path and imports secure_loader, which patches torch.load so
# encrypted weights decrypt only in RAM. No-op for plaintext; off with RAID_SECURE_LOADER=off.
import os, sys
# Intel Fortran runtime (loaded with torch/MKL) aborts the process on a console close event otherwise.
os.environ.setdefault("FOR_DISABLE_CONSOLE_CTRL_HANDLER", "1")
try:
    _here = os.path.dirname(os.path.abspath(__file__))
    _src = os.path.abspath(os.path.join(_here, "..", "..", "..", "src"))  # .venv/Lib/site-packages -> icebow/src
    if os.path.isdir(_src) and _src not in sys.path:
        sys.path.insert(0, _src)
    import clashrl.security.secure_loader  # noqa: F401  (auto-arms torch.load)
except Exception:
    pass
