from __future__ import annotations

import sys
from pathlib import Path

from app.config import settings
from app.engine.env import Policy, random_policy

# The policies the app can play a seat with, so people can play against them
# (see POST /games/{id}/ai/play in app/routers/agent.py):
#
# - "scripted": the scripted player (app/engine/scripted.py);
# - "random": random legal actions;
# - "model:<run>/<file>": a trained checkpoint, ml/runs/<run>/<file>
#   (see ml/README.md) - only offered when PyTorch and the ml package can be
#   imported, as the backend's image may not have them.

SCRIPTED = "scripted"
RANDOM = "random"
MODEL = "model:"

_loaded: dict[str, Policy] = {}


def _runs() -> Path:
    return Path(settings.ml_runs_dir)


def _ml_importable() -> bool:
    # PyTorch, and the ml package (in the folder above the runs').
    root = str(_runs().resolve().parent.parent)
    if root not in sys.path:
        sys.path.append(root)
    try:
        import torch  # noqa: F401

        import ml.policy  # noqa: F401
    except ImportError:
        return False
    return True


def _checkpoint(policy_id: str) -> Path | None:
    # A model policy's checkpoint, if it's one in the runs folder.
    relative = Path(policy_id.removeprefix(MODEL))
    if relative.is_absolute() or ".." in relative.parts or relative.suffix != ".pt":
        return None
    path = _runs() / relative
    return path if path.is_file() else None


def _checkpoints() -> list[Path]:
    # Each run's latest checkpoint (model.pt), the newest first.
    found = [p for p in _runs().glob("*/model.pt") if p.is_file()]
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def available() -> list[dict]:
    # What can play a seat: {"id", "name"} - trained models first (the
    # newest first), then the scripted player and random play.
    found = []
    if _runs().is_dir() and _ml_importable():
        for path in _checkpoints():
            relative = path.relative_to(_runs()).as_posix()
            found.append({"id": f"{MODEL}{relative}", "name": f"Trained model: {path.parent.name}"})
    found.append({"id": SCRIPTED, "name": "Scripted player"})
    found.append({"id": RANDOM, "name": "Random play"})
    return found


def valid(policy_id: str) -> bool:
    if policy_id in (SCRIPTED, RANDOM):
        return True
    return policy_id.startswith(MODEL) and _checkpoint(policy_id) is not None and _ml_importable()


def get(policy_id: str) -> Policy:
    # The policy, loaded once (a model's kept in memory after).
    if policy_id not in _loaded:
        if policy_id == SCRIPTED:
            from app.engine.scripted import scripted

            _loaded[policy_id] = scripted
        elif policy_id == RANDOM:
            _loaded[policy_id] = random_policy
        else:
            path = _checkpoint(policy_id)
            if path is None or not _ml_importable():
                raise ValueError(f"no such policy: {policy_id}")
            from ml.policy import ModelPolicy

            _loaded[policy_id] = ModelPolicy(str(path), greedy=True)
    return _loaded[policy_id]
