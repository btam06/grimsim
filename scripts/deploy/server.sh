#!/usr/bin/env bash
# Runs on the server, in the project's folder (see docs/deploy.md):
#
#   scripts/deploy/server.sh deploy <commit>   - the CI/CD pipeline's deploy:
#       the database backed up (backups/server/), the code moved to that
#       commit, the app rebuilt and restarted, and back to the commit before
#       if it doesn't come up healthy;
#   scripts/deploy/server.sh data              - after push-data.sh synced the
#       game data: the backend restarted (it seeds at startup), and the data
#       before restored if it doesn't come up healthy.
#
# (All in main(), read in full before it runs: `git reset` rewrites this
# file while it's running.)

main() {
  set -euo pipefail
  cd "$(dirname "$0")/../.."
  local compose=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)

  healthy() {
    # Up to about three minutes: startup runs migrations and seeding. Until
    # the backend's up, nginx answers 502 - expected, so the tries are quiet
    # and only the last one's error is shown, if it never comes up.
    echo "waiting for the backend to come up..."
    for _ in $(seq 60); do
      if curl -fs -o /dev/null --max-time 3 http://127.0.0.1:8080/api/health; then
        echo "healthy"
        return 0
      fi
      sleep 3
    done
    curl -fsS -o /dev/null --max-time 3 http://127.0.0.1:8080/api/health || true
    return 1
  }

  backup() {
    mkdir -p backups/server
    if [ -n "$("${compose[@]}" ps -q --status running db)" ]; then
      local out="backups/server/$(date +%Y%m%d-%H%M%S)-$(git rev-parse --short HEAD).dump"
      "${compose[@]}" exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$out"
      echo "database backed up to $out"
      # (The last ten are kept.)
      ls -1t backups/server/*.dump | tail -n +11 | xargs -r rm --
    fi
  }

  case "${1:-}" in
    deploy)
      local commit="${2:?usage: server.sh deploy <commit>}"
      local previous
      previous="$(git rev-parse HEAD)"
      git fetch --quiet origin
      git cat-file -e "${commit}^{commit}"
      backup
      git reset --hard --quiet "$commit"
      "${compose[@]}" up --build -d --remove-orphans
      if healthy; then
        docker image prune -f > /dev/null
        echo "deployed $(git rev-parse --short HEAD)"
      else
        echo "not healthy - back to $(git rev-parse --short "$previous")" >&2
        "${compose[@]}" logs --tail 80 backend >&2 || true
        git reset --hard --quiet "$previous"
        "${compose[@]}" up --build -d --remove-orphans
        healthy || echo "and the commit before isn't healthy either" >&2
        echo "(migrations it ran aren't undone - the backup before it is in backups/server/)" >&2
        exit 1
      fi
      ;;
    data)
      "${compose[@]}" restart backend
      if healthy; then
        rm -rf backups/server/data.prev
        echo "data live"
      else
        echo "not healthy with the new data - restoring the data before" >&2
        "${compose[@]}" logs --tail 80 backend >&2 || true
        if [ -d backups/server/data.prev ]; then
          rsync -a --delete backups/server/data.prev/ backend/app/data/
          "${compose[@]}" restart backend
          healthy || echo "and it isn't healthy with the data before either" >&2
        fi
        exit 1
      fi
      ;;
    *)
      echo "usage: server.sh deploy <commit> | data" >&2
      exit 2
      ;;
  esac
}

main "$@"
exit $?
