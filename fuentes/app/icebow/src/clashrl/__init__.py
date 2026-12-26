"""Learning Clash Royale bot: imitation learning (behaviour cloning) then RL fine-tune."""

# Arm the model-protection layer as early as possible: importing any clashrl module
# installs the torch.load interceptor so encrypted weights decrypt only in RAM.
# No-op for plaintext weights; disable with RAID_SECURE_LOADER=off.
try:  # never let protection wiring break an import that does not need weights
    from . import security as _security  # noqa: F401
except Exception:
    pass
