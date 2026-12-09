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
# - "model:<run>/<file>": a trained model, ml/runs/<run>/<file> (see
#   ml/README.md): model.npz, its weights exported for numpy (see
#   app/engine/trained.py - the production image has no PyTorch), or else
#   model.pt, a PyTorch checkpoint - only when PyTorch and the ml package
#   can be imported.

SCRIPTED = "scripted"
RANDOM = "random"
MODEL = "model:"

# Loaded policies, by id and their file's time (a run published again is
# read again).
_loaded: dict[tuple[str, float], Policy] = {}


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
    if relative.is_absolute() or ".." in relative.parts or relative.suffix not in (".pt", ".npz"):
        return None
    path = _runs() / relative
    return path if path.is_file() else None


def _checkpoints() -> list[Path]:
    # Each run's model the app can play: its model.npz, or (with PyTorch)
    # its latest checkpoint, model.pt - the newest first.
    found = []
    for run in (p for p in _runs().iterdir() if p.is_dir()):
        if (run / "model.npz").is_file():
            found.append(run / "model.npz")
        elif (run / "model.pt").is_file() and _ml_importable():
            found.append(run / "model.pt")
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def available() -> list[dict]:
    # What can play a seat: {"id", "name"} - trained models first (the
    # newest first), then the scripted player and random play.
    found = []
    if _runs().is_dir():
        for path in _checkpoints():
            relative = path.relative_to(_runs()).as_posix()
            found.append({"id": f"{MODEL}{relative}", "name": f"Trained model: {path.parent.name}"})
    found.append({"id": SCRIPTED, "name": "Scripted player"})
    found.append({"id": RANDOM, "name": "Random play"})
    return found


def valid(policy_id: str) -> bool:
    if policy_id in (SCRIPTED, RANDOM):
        return True
    path = _checkpoint(policy_id) if policy_id.startswith(MODEL) else None
    return path is not None and (path.suffix == ".npz" or _ml_importable())


def get(policy_id: str) -> Policy:
    # The policy, loaded once (a model's kept in memory after, until its
    # file changes).
    if policy_id == SCRIPTED:
        from app.engine.scripted import scripted

        return scripted
    if policy_id == RANDOM:
        return random_policy
    if not valid(policy_id):
        raise ValueError(f"no such policy: {policy_id}")
    path = _checkpoint(policy_id)
    key = (policy_id, path.stat().st_mtime)
    if key not in _loaded:
        if path.suffix == ".npz":
            from app.engine.trained import TrainedPolicy

            _loaded[key] = TrainedPolicy(path)
        else:
            from ml.policy import ModelPolicy

            _loaded[key] = ModelPolicy(str(path), greedy=True)
    return _loaded[key]
