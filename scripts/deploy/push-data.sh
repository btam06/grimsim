#!/usr/bin/env bash
# Puts this machine's game data (backend/app/data - not committed, so the
# pipeline can't) live on the server, from the project's root:
#
#   scripts/deploy/push-data.sh
#
# The data there now is kept, the new data copied over, and the backend
# restarted to seed it; if it doesn't come up healthy (e.g. a datasheet
# naming an ability that doesn't exist), the data before is put back (see
# server.sh data). Where the server is comes from deploy.env (see
# deploy.env.example).

set -euo pipefail
cd "$(dirname "$0")/../.."
[ -f deploy.env ] || { echo "no deploy.env (see deploy.env.example)" >&2; exit 1; }
# shellcheck disable=SC1091
source deploy.env
: "${DEPLOY_HOST:?deploy.env needs DEPLOY_HOST}" "${DEPLOY_PATH:?deploy.env needs DEPLOY_PATH}"
port="${DEPLOY_PORT:-22}"
ssh_cmd=(ssh -p "$port" -o BatchMode=yes)
there="${DEPLOY_PATH%/}"

"${ssh_cmd[@]}" "$DEPLOY_HOST" "cd '$there' && mkdir -p backups/server backend/app/data && rm -rf backups/server/data.prev && cp -a backend/app/data backups/server/data.prev"
rsync -az --delete -e "${ssh_cmd[*]}" backend/app/data/ "$DEPLOY_HOST:$there/backend/app/data/"
"${ssh_cmd[@]}" "$DEPLOY_HOST" "cd '$there' && scripts/deploy/server.sh data"
