from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import time
from pathlib import Path

from ml.export import export

# Puts a run's model live: its checkpoint (model.pt) exported for numpy and
# checked (ml/export.py), then copied to the server's ml/runs/<run>/ - the
# app offers it as an opponent from the next time its list is opened, with
# no restart. ml.ppo does this when a run finishes (--no-publish not to).
#
#     python -m ml.publish ml/runs/<run>
#
# Where the server is comes from deploy.env at the project's root (not
# committed - see deploy.env.example): DEPLOY_HOST (user@host), DEPLOY_PATH
# (the project's folder there) and DEPLOY_PORT (ssh's, 22 if not given).
# Without it the model's only exported.

ROOT = Path(__file__).resolve().parent.parent


def settings(path: Path = ROOT / "deploy.env") -> dict[str, str]:
    found = {}
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                found[key.strip()] = value.strip().strip("'\"")
    return found


def publish(run: str | Path, config: dict[str, str] | None = None) -> Path:
    run = Path(run)
    out = export(run / "model.pt")
    record = run / "published.json"
    record.write_text(json.dumps({"run": run.name, "exported": time.strftime("%Y-%m-%d %H:%M:%S")}) + "\n")
    config = settings() if config is None else config
    if not config.get("DEPLOY_HOST") or not config.get("DEPLOY_PATH"):
        print(f"exported {out} (no deploy.env: not published)")
        return out
    host, port = config["DEPLOY_HOST"], config.get("DEPLOY_PORT", "22")
    there = f"{config['DEPLOY_PATH'].rstrip('/')}/ml/runs/{run.name}"
    ssh = ["ssh", "-p", port, "-o", "BatchMode=yes"]
    subprocess.run([*ssh, host, f"mkdir -p {shlex.quote(there)}"], check=True)
    # (rsync writes to a temporary file and renames it: the app never reads
    # half a model.)
    subprocess.run(
        ["rsync", "-a", "-e", " ".join(shlex.quote(a) for a in ssh), str(out), str(record), f"{host}:{there}/"],
        check=True,
    )
    print(f"published {run.name} to {host}:{there}")
    return out


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Put a run's model live.")
    parser.add_argument("runs", nargs="+", help="ml/runs/<run> folders")
    for run in parser.parse_args(argv).runs:
        publish(run)


if __name__ == "__main__":
    main()
