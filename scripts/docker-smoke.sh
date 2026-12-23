#!/usr/bin/env bash
# Isolated Docker smoke test. No published ports, host volumes or production credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
tag="smk-check-$(openssl rand -hex 6)"
cleanup() {
  docker rm -fv "$tag-api" "$tag-db" >/dev/null 2>&1 || :
  docker network rm "$tag" >/dev/null 2>&1 || :
  docker image rm "$tag" >/dev/null 2>&1 || :
}
trap cleanup EXIT
docker build --pull -t "$tag" backend
docker network create --internal "$tag" >/dev/null
docker run -d --name "$tag-db" --network "$tag" mongo:7.0 >/dev/null
for key in JWT_SECRET JWT_SECRET_ORG ADMIN_PASSWORD FOUNDER_PASSWORD; do
  export "$key=$(openssl rand -hex 24)"
done
docker run -d --name "$tag-api" --network "$tag" \
  -e SMK_PROTECT_EXISTING_ACCOUNTS=true -e JWT_SECRET -e JWT_SECRET_ORG -e ADMIN_PASSWORD -e FOUNDER_PASSWORD \
  -e MONGO_URL="mongodb://$tag-db:27017" -e DB_NAME=test_fin -e DB_NAME_ORG=test_org \
  -e ADMIN_EMAIL=studio@example.org -e FOUNDER_EMAIL=studio@example.org \
  -e FRONTEND_URL=https://studio.example.org -e PORT=8000 "$tag" >/dev/null
docker exec -i "$tag-api" python - <scripts/probe.py
