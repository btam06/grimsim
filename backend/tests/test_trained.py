import json
import random
from types import SimpleNamespace

import numpy as np
import pytest

from app.engine import features, opponents
from app.engine.trained import TrainedPolicy

# Trained models played with numpy (app/engine/trained.py), and offered as
# opponents. (That it scores as the PyTorch model does is ml/tests'.)


def _weights(hidden=16, layers=1, heads=2, seed=0) -> dict:
    # Made-up weights, named and shaped as ml/model.py's Policy's.
    rng = np.random.default_rng(seed)
    w = {}

    def linear(name, inputs, outputs):
        w[f"{name}.weight"] = rng.normal(0, 0.3, (outputs, inputs)).astype(np.float32)
        w[f"{name}.bias"] = rng.normal(0, 0.1, outputs).astype(np.float32)

    def mlp(name, inputs, outputs):
        linear(f"{name}.0", inputs, hidden)
        linear(f"{name}.2", hidden, outputs)

    mlp("unit_in", features.UNIT_SIZE, hidden)
    for i in range(layers):
        p = f"units.layers.{i}"
        w[f"{p}.self_attn.in_proj_weight"] = rng.normal(0, 0.3, (3 * hidden, hidden)).astype(np.float32)
        w[f"{p}.self_attn.in_proj_bias"] = np.zeros(3 * hidden, np.float32)
        linear(f"{p}.self_attn.out_proj", hidden, hidden)
        linear(f"{p}.linear1", hidden, 2 * hidden)
        linear(f"{p}.linear2", 2 * hidden, hidden)
        for norm in ("norm1", "norm2"):
            w[f"{p}.{norm}.weight"] = np.ones(hidden, np.float32)
            w[f"{p}.{norm}.bias"] = np.zeros(hidden, np.float32)
    mlp("global_in", features.GLOBAL_SIZE, hidden)
    mlp("state", 3 * hidden, hidden)
    mlp("action_in", features.ACTION_SIZE, hidden)
    mlp("score", 4 * hidden, 1)
    mlp("value", hidden, 1)
    w["config"] = np.array(json.dumps({"hidden": hidden, "layers": layers, "heads": heads}))
    w["sizes"] = np.array([features.GLOBAL_SIZE, features.UNIT_SIZE, features.ACTION_SIZE])
    return w


def _model(path, **kwargs):
    np.savez(path, **_weights(**kwargs))
    return path


def _obs(actions: int, seed: int = 0) -> dict:
    rng = random.Random(seed)
    size = 2 * features.MAX_UNITS
    mask = [1 if i in (0, 1, 2, features.MAX_UNITS, features.MAX_UNITS + 1) else 0 for i in range(size)]
    return {
        "global": [rng.random() for _ in range(features.GLOBAL_SIZE)],
        "units": [[rng.random() for _ in range(features.UNIT_SIZE)] for _ in range(size)],
        "unit_mask": mask,
        "actions": [[rng.random() for _ in range(features.ACTION_SIZE)] for _ in range(actions)],
        "action_units": [i % 3 for i in range(actions)],
        "action_targets": [features.MAX_UNITS if i % 2 else -1 for i in range(actions)],
    }


def test_it_scores_each_action_whatever_their_order(tmp_path):
    policy = TrainedPolicy(_model(tmp_path / "model.npz"))
    obs = _obs(5)
    scores = policy.scores(obs)
    assert scores.shape == (5,) and np.isfinite(scores).all()
    order = [3, 0, 4, 1, 2]
    shuffled = dict(obs, **{k: [obs[k][i] for i in order] for k in ("actions", "action_units", "action_targets")})
    assert np.allclose(policy.scores(shuffled), scores[order], atol=1e-5)


def test_empty_unit_slots_change_nothing(tmp_path):
    # What's in a slot no unit fills doesn't matter.
    policy = TrainedPolicy(_model(tmp_path / "model.npz"))
    obs = _obs(4)
    noisy = dict(obs, units=[u if m else [9.0] * len(u) for u, m in zip(obs["units"], obs["unit_mask"])])
    assert np.allclose(policy.scores(noisy), policy.scores(obs), atol=1e-5)


def test_it_plays_the_best_action_and_the_first_of_a_tie(tmp_path):
    policy = TrainedPolicy(_model(tmp_path / "model.npz"))
    obs = _obs(4)
    decision = SimpleNamespace(obs=obs, actions=[{}] * 4)
    assert policy(decision, random.Random(0)) == int(np.argmax(policy.scores(obs)))
    same = dict(obs, **{k: [obs[k][1]] * 3 for k in ("actions", "action_units", "action_targets")})
    assert policy(SimpleNamespace(obs=same, actions=[{}] * 3), random.Random(0)) == 0


def test_a_model_of_other_features_is_refused(tmp_path):
    weights = _weights()
    weights["sizes"] = np.array([1, 2, 3])
    np.savez(tmp_path / "model.npz", **weights)
    with pytest.raises(ValueError, match="features of sizes"):
        TrainedPolicy(tmp_path / "model.npz")


def test_exported_models_are_offered_without_pytorch(tmp_path, monkeypatch):
    monkeypatch.setattr(opponents.settings, "ml_runs_dir", str(tmp_path))
    monkeypatch.setattr(opponents, "_ml_importable", lambda: False)
    (tmp_path / "first").mkdir()
    _model(tmp_path / "first" / "model.npz")
    (tmp_path / "torch-only").mkdir()
    (tmp_path / "torch-only" / "model.pt").write_bytes(b"")
    found = [o["id"] for o in opponents.available()]
    assert "model:first/model.npz" in found and "model:torch-only/model.pt" not in found
    assert opponents.valid("model:first/model.npz")
    assert not opponents.valid("model:torch-only/model.pt")
    assert not opponents.valid("model:../first/model.npz")
    assert isinstance(opponents.get("model:first/model.npz"), TrainedPolicy)
