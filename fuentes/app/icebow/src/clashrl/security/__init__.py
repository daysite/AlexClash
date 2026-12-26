"""RAID SDK model-protection layer.

Keeps the YOLO/RL weights encrypted at rest and decrypts them only in RAM,
after a valid Prime Auth license has released the per-app MODEL_KEY.

Public surface:
    from clashrl.security import secure_loader
    secure_loader.configure(license_key=..., hwid=...)   # once, at startup
"""
from . import prime_client, secure_loader  # noqa: F401

__all__ = ["prime_client", "secure_loader"]
