from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np
import torch

from app.engine import features
from app.engine.trained import TrainedPolicy
from ml import batch, model

# A checkpoint's weights for the app to play without PyTorch (see
# backend/app/engine/trained.py): model.pt -> model.npz beside it, checked
# to score actions as the PyTorch model does before it's kept.
#
#     python -m ml.export ml/runs/<run>/model.pt


def sample_obs(actions: int, rng: random.Random) -> dict:
    # A made-up observation of features.observe's shapes, some unit slots
    # empty, some actions without a unit or target.
    size = 2 * features.MAX_UNITS
    mask = [1 if rng.random() < 0.5 or i in (0, features.MAX_UNITS) else 0 for i in range(size)]
    real = [i for i in range(size) if mask[i]]
    return {
        "global": [rng.uniform(-1, 1) for _ in range(features.GLOBAL_SIZE)],
        "units": [[rng.uniform(-1, 1) for _ in range(features.UNIT_SIZE)] for _ in range(size)],
        "unit_mask": mask,
        "actions": [[rng.uniform(-1, 1) for _ in range(features.ACTION_SIZE)] for _ in range(actions)],
        "action_units": [rng.choice(real + [-1]) for _ in range(actions)],
        "action_targets": [rng.choice(real + [-1]) for _ in range(actions)],
    }


def max_difference(policy: model.Policy, trained: TrainedPolicy, samples: int = 25) -> float:
    # The largest difference in any action's score, PyTorch's against numpy's.
    rng = random.Random(0)
    worst = 0.0
    with torch.no_grad():
        for i in range(samples):
            obs = sample_obs(1 + i % 12, rng)
            logits, _ = policy(batch.collate([batch.encode(obs)]))
            expected = logits[0, : len(obs["actions"])].numpy()
            worst = max(worst, float(np.abs(trained.scores(obs) - expected).max()))
    return worst


def export(checkpoint: str | Path, tolerance: float = 1e-3) -> Path:
    checkpoint = Path(checkpoint)
    policy = model.load(checkpoint).eval()
    out = checkpoint.with_suffix(".npz")
    staging = out.with_name(out.stem + ".tmp.npz")
    weights = {k: v.detach().cpu().numpy().astype(np.float32) for k, v in policy.state_dict().items()}
    np.savez(
        staging,
        config=np.array(json.dumps(policy.config)),
        sizes=np.array([features.GLOBAL_SIZE, features.UNIT_SIZE, features.ACTION_SIZE]),
        **weights,
    )
    difference = max_difference(policy, TrainedPolicy(staging))
    if difference > tolerance:
        staging.unlink()
        raise ValueError(f"{checkpoint}: numpy scores differ from PyTorch's by {difference:.2g}")
    staging.replace(out)
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Export a checkpoint for the app to play with numpy.")
    parser.add_argument("checkpoints", nargs="+")
    for path in parser.parse_args(argv).checkpoints:
        print("exported", export(path))


if __name__ == "__main__":
    main()
