from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np

from app.engine import features

# A trained model (ml/model.py's Policy) run with numpy, so the app can play
# against one without PyTorch: its weights exported from a checkpoint by
# ml/export.py to a .npz file. The same network, layer for layer - ml's
# tests check the two score every action alike.
#
# Units go through a small transformer (each unit seeing every other), and
# with the game-wide numbers make the state; each action is scored from its
# own features, its unit's and target's (by slot), and the state.

LAYER_NORM_EPS = 1e-5
# Scores this close are a tie (numpy's rounding differs from PyTorch's by
# about 1e-6).
TIE = 1e-5


class TrainedPolicy:
    def __init__(self, path: str | Path) -> None:
        with np.load(path, allow_pickle=False) as found:
            self.w = {k: found[k].astype(np.float32) for k in found.files if k not in ("config", "sizes")}
            self.config = json.loads(str(found["config"]))
            sizes = tuple(int(s) for s in found["sizes"])
        today = (features.GLOBAL_SIZE, features.UNIT_SIZE, features.ACTION_SIZE)
        if sizes != today:
            raise ValueError(
                f"{path} was trained on features of sizes {sizes}, not today's {today} "
                "(see app/engine/features.py)"
            )
        self.path = str(path)

    def __call__(self, decision, rng: random.Random) -> int:
        # The best-scored of the decision's actions: the first of any tied
        # (actions that look the same score the same, to rounding), as
        # PyTorch's argmax picks.
        scores = self.scores(decision.obs)[: len(decision.actions)]
        return int(np.flatnonzero(scores >= scores.max() - TIE)[0])

    def scores(self, obs: dict) -> np.ndarray:
        # Each of the observation's actions' score (its logit).
        units = np.asarray(obs["units"], dtype=np.float32)
        mask = np.asarray(obs["unit_mask"], dtype=bool)
        x = self._mlp("unit_in", units)
        for i in range(self.config["layers"]):
            x = self._encoder_layer(f"units.layers.{i}", x, mask)
        x = x * mask[:, None]
        half = features.MAX_UNITS

        def mean(part: np.ndarray, part_mask: np.ndarray) -> np.ndarray:
            return part.sum(0) / max(int(part_mask.sum()), 1)

        state = self._mlp(
            "state",
            np.concatenate(
                [
                    self._mlp("global_in", np.asarray(obs["global"], dtype=np.float32)),
                    mean(x[:half], mask[:half]),
                    mean(x[half:], mask[half:]),
                ]
            ),
        )
        actions = np.asarray(obs["actions"], dtype=np.float32).reshape(-1, features.ACTION_SIZE)
        if not len(actions):
            return np.zeros(0, dtype=np.float32)

        def unit_at(slots) -> np.ndarray:
            slots = np.asarray(slots, dtype=np.int64)
            return x[np.clip(slots, 0, None)] * (slots >= 0)[:, None]

        scored = np.concatenate(
            [
                self._mlp("action_in", actions),
                unit_at(obs["action_units"]),
                unit_at(obs["action_targets"]),
                np.broadcast_to(state, (len(actions), state.shape[-1])),
            ],
            -1,
        )
        return self._mlp("score", scored)[..., 0]

    def _linear(self, name: str, x: np.ndarray) -> np.ndarray:
        return x @ self.w[f"{name}.weight"].T + self.w[f"{name}.bias"]

    def _mlp(self, name: str, x: np.ndarray) -> np.ndarray:
        # Linear, ReLU, linear (ml/model.py's _mlp).
        return self._linear(f"{name}.2", np.maximum(self._linear(f"{name}.0", x), 0))

    def _norm(self, name: str, x: np.ndarray) -> np.ndarray:
        mean = x.mean(-1, keepdims=True)
        var = ((x - mean) ** 2).mean(-1, keepdims=True)
        return (x - mean) / np.sqrt(var + LAYER_NORM_EPS) * self.w[f"{name}.weight"] + self.w[f"{name}.bias"]

    def _encoder_layer(self, name: str, x: np.ndarray, mask: np.ndarray) -> np.ndarray:
        # PyTorch's TransformerEncoderLayer (post-norm, ReLU, no dropout):
        # self-attention over the units there are, then a feed-forward.
        x = self._norm(f"{name}.norm1", x + self._attention(f"{name}.self_attn", x, mask))
        feed = self._linear(f"{name}.linear2", np.maximum(self._linear(f"{name}.linear1", x), 0))
        return self._norm(f"{name}.norm2", x + feed)

    def _attention(self, name: str, x: np.ndarray, mask: np.ndarray) -> np.ndarray:
        heads = self.config["heads"]
        n, size = x.shape
        per = size // heads
        qkv = x @ self.w[f"{name}.in_proj_weight"].T + self.w[f"{name}.in_proj_bias"]
        q, k, v = (qkv[:, i * size:(i + 1) * size].reshape(n, heads, per).transpose(1, 0, 2) for i in range(3))
        logits = q @ k.transpose(0, 2, 1) / np.sqrt(per)
        logits = np.where(mask[None, None, :], logits, -np.inf)
        top = logits.max(-1, keepdims=True)
        top = np.where(np.isfinite(top), top, 0)
        weights = np.exp(logits - top)
        weights = weights / np.maximum(weights.sum(-1, keepdims=True), 1e-30)
        out = (weights @ v).transpose(1, 0, 2).reshape(n, size)
        return out @ self.w[f"{name}.out_proj.weight"].T + self.w[f"{name}.out_proj.bias"]
