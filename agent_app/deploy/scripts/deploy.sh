#!/usr/bin/env bash
# Usage:
#   ./deploy/scripts/deploy.sh build                 build images on this server and start them
#   ./deploy/scripts/deploy.sh registry [tag]        pull images from GHCR and start them (tag = sha-xxxxxxx or latest)
# Rollback = run `registry` again with the previous tag.
set -euo pipefail

DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DEPLOY_DIR"

MODE="${1:-build}"
TAG="${2:-}"

[ -f .env ] || { echo "Missing $DEPLOY_DIR/.env (copy .env.example and fill it in)" >&2; exit 1; }

if [ -n "$TAG" ]; then
  [[ "$TAG" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "Invalid tag: $TAG" >&2; exit 1; }
  sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=$TAG/" .env
fi

echo "Validating compose file..."
docker compose config -q

case "$MODE" in
  build)    docker compose up -d --build --remove-orphans ;;
  registry) docker compose pull && docker compose up -d --remove-orphans ;;
  *) echo "Unknown mode: $MODE (use build or registry)" >&2; exit 1 ;;
esac

BIND="$(grep -E '^BIND_IP=' .env | cut -d= -f2 || true)"; BIND="${BIND:-127.0.0.1}"
PORT="$(grep -E '^FRONTEND_PORT=' .env | cut -d= -f2 || true)"; PORT="${PORT:-8080}"

echo "Smoke test on http://$BIND:$PORT/api/healthz ..."
for _ in $(seq 1 15); do
  if curl -fsS "http://$BIND:$PORT/api/healthz" >/dev/null; then
    echo "Healthy."; docker compose ps; docker image prune -f >/dev/null; exit 0
  fi
  sleep 2
done
echo "Health check failed. Recent backend logs:" >&2
docker compose logs --tail=40 backend >&2
exit 1