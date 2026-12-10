# Deploying

The app runs on one small Debian server with Docker Compose. Three things
change on it, each in its own way:

| What | How it gets there | When |
|---|---|---|
| Code | GitHub Actions (`.github/workflows/ci-cd.yml`): tests, then SSH to the server and `scripts/deploy/server.sh deploy <commit>` | every push to `main` that passes |
| Trained models | `ml/publish.py`: `model.pt` exported to `model.npz`, checked, `rsync`ed to the server's `ml/runs/<run>/` | when you run `python -m ml.publish` |
| Game data (`backend/app/data`, not committed) | `scripts/deploy/push-data.sh`: `rsync`ed to the server, backend restarted | when you run it |

Production is `docker-compose.yml` plus `docker-compose.prod.yml`:

- Caddy is on ports 80 and 443. It gets and renews HTTPS certificates for `SITE_DOMAIN` itself and serves the app at `SITE_PATH` there (`https://<SITE_DOMAIN><SITE_PATH>/`). Anything else on the domain is a 404.
- nginx is behind Caddy, behind a password. The app has no logins, and anyone who reached it could delete everything. It's also on `127.0.0.1:8080`, for checks on the server itself.
- The game data is mounted rather than built into the image.
- The backend image has no PyTorch. Trained models are played with numpy (`backend/app/engine/trained.py`).

The server's address and domain are never in the repository. The pipeline gets the address from GitHub secrets, your machine gets it from `deploy.env`, and the server gets its domain from its `.env`. None of these is committed.

## The server, once

These steps are for Debian 12 on the smallest Linode.

1. **Swap.** Building the frontend needs more than 1 GB of memory.

   ```sh
   sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
   sudo mkswap /swapfile && sudo swapon /swapfile
   echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
   ```

2. **Docker, with its Compose plugin, and the tools the scripts use.** Install Docker from
   [Docker's Debian repository](https://docs.docker.com/engine/install/debian/), then:

   ```sh
   sudo apt install -y git rsync curl
   ```

3. **A user to deploy as, and the project's folder.**

   ```sh
   sudo adduser --disabled-password --gecos "" deploy
   sudo usermod -aG docker deploy
   sudo mkdir /opt/grimsim && sudo chown deploy: /opt/grimsim
   ```

   Add two public keys to `/home/deploy/.ssh/authorized_keys`: yours, and one made only for the pipeline.

   ```sh
   ssh-keygen -t ed25519 -f grimsim-ci -N "" -C grimsim-ci
   ```

4. **A firewall.** In the Linode Cloud Firewall, allow inbound traffic only on TCP 22 (SSH), TCP 80 (HTTP, which Caddy redirects to HTTPS and uses to get certificates) and TCP and UDP 443 (HTTPS).

5. **DNS.** At your registrar, point the domain at the server: an `A` record for `@` (or the subdomain you use) with the server's IPv4 address, and an `AAAA` record with its IPv6 address if you like. Caddy can only get a certificate once this resolves.

## The first upload

From the project's root on your machine, copy the repository up, `.git` included, so that the pipeline can `git fetch` from GitHub later. Leave out what's big or local:

```sh
rsync -az --exclude node_modules --exclude frontend/dist --exclude .pytest_cache \
  --exclude __pycache__ --exclude ml/.venv --exclude ml/runs --exclude ml/data \
  --exclude saves --exclude backups --exclude .claude --exclude .env --exclude deploy.env \
  ./ deploy@<server>:/opt/grimsim/
```

The game data (`backend/app/data`) goes up with it. The server's code is reset to the commit being deployed on every deploy, so commit anything you want live first. Git-ignored files, such as the data, are left alone.

Then on the server, in `/opt/grimsim`:

```sh
cp .env.example .env              # set a strong POSTGRES_PASSWORD, SITE_DOMAIN and SITE_PATH
mkdir -p nginx/auth
docker run --rm httpd:2.4-alpine htpasswd -nbB <user> '<password>' > nginx/auth/htpasswd
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
curl -fsS http://127.0.0.1:8080/api/health
```

Then open `https://<SITE_DOMAIN><SITE_PATH>/`. If HTTPS doesn't come up, `docker compose ... logs caddy` says why (usually DNS that doesn't point here yet, or 80 closed).

Last, the units' points. They're not in the game data: they're imported into the database from the Munitorum Field Manual website, so a new database has none. They're kept in the database, so deploys and restarts don't lose them. Run this again when GW updates points:

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend \
  python -m app.services.import.unit_points
```

To give your machine and the server the same points, fetch them once, save them, and import that file on both. `saves/` is mounted in the container on both:

```sh
# on your machine: fetch, save and import
docker compose exec backend python -m app.services.import.unit_points --save /app/saves/points.json
scp saves/points.json deploy@<server>:/opt/grimsim/saves/
# on the server: import the same file
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec backend \
  python -m app.services.import.unit_points --from-file /app/saves/points.json
```

## The pipeline

In the GitHub repository, go to Settings → Environments, create an environment called `production`, and give it these secrets:

| Secret | Value |
|---|---|
| `DEPLOY_HOST` | `deploy@<server>` |
| `DEPLOY_PATH` | `/opt/grimsim` |
| `DEPLOY_PORT` | ssh's port (optional, 22) |
| `DEPLOY_SSH_KEY` | the private half of `grimsim-ci` |
| `DEPLOY_KNOWN_HOSTS` | the output of `ssh-keyscan -H <server>` |

Since the repository is public, keep these as environment secrets. Pull requests from forks never get them, and only pushes to `main` deploy.

Each deploy does the following:

1. Backs up the database to `backups/server/` (the last ten are kept).
2. Moves the code to the pushed commit.
3. Rebuilds and restarts the containers.
4. Waits for `/api/health`.

If the app doesn't come up healthy, the deploy moves back to the commit before and fails. Migrations that already ran aren't undone. To restore the database from the backup taken just before:

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml exec -T db \
  sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' < backups/server/<file>.dump
```

To roll back to an earlier commit, re-run that commit's workflow run in the Actions tab. A re-run deploys the commit it ran for.

## Models and data, from your machine

Copy `deploy.env.example` to `deploy.env` and fill it in. It uses the same host and path as the secrets.

- **Models.** Training never uploads anything. To put a run's model live, run the command below. The model is offered as an opponent from the next time the app's opponent list is opened, with no restart.

  ```sh
  ml/.venv/bin/python -m ml.publish ml/runs/<run>
  ```

  An exported model is refused if numpy doesn't score actions as PyTorch does, or if it was trained on features of other sizes than the app's (see `backend/app/engine/features.py`).

- **Data.** Run:

  ```sh
  scripts/deploy/push-data.sh
  ```

  It keeps the data that's there, copies yours over and restarts the backend. If the backend doesn't come up healthy (for example, bad data stops startup), it puts the old data back.

## Locally

`docker compose up --build -d` works as before. The image has no PyTorch, so the app offers the runs that have a `model.npz` (export one with `ml/.venv/bin/python -m ml.export ml/runs/<run>/model.pt`). To also play `model.pt` checkpoints that haven't been exported, build with PyTorch:

```sh
docker compose build --build-arg WITH_TORCH=true backend
```

## Logins

The site's password is nginx's basic auth, with the logins in `nginx/auth/htpasswd` on the server. The app's **Account** tab manages them: everyone can change their own password, and admins can add and remove logins, set others' passwords and make others admins. Changes take effect on the next request, with no restart.

The admins are listed in `nginx/auth/admins`. The first time the tab is used, every login that exists then becomes an admin, which means the one you made by hand. You can't remove your own login or take away your own admin, so there's always at least one admin.

If you're locked out, make a login by hand on the server as above (append with `>>`), and add its name to `nginx/auth/admins`.

## Changing the domain or path

Change `SITE_DOMAIN` or `SITE_PATH` in the server's `.env`, then rebuild, since the path is built into the frontend:

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
```
