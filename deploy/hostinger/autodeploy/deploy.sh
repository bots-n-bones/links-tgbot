#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

state=/var/lib/bnb-links-deploy
repo=$state/repo
compose_dir=/docker/bnb-links/deploy/hostinger
services=(api worker bot beat)
overlay=$compose_dir/compose.release.yml
previous=$state/previous.yml
candidate=$state/candidate.yml
pending=$state/pending

exec 9>"$state/deploy.lock"
flock -n 9 || exit 0

cd "$compose_dir"
deploy() {
    docker compose up -d --wait --wait-timeout 150 --no-deps --no-build "${services[@]}" || return
    curl --fail --silent --show-error --max-time 10 http://127.0.0.1:8010/health || return
    printf '\n'
    docker compose exec -T worker celery -A worker.tasks inspect ping --timeout=10
}

rollback() {
    echo "Restoring the previous application images"
    install -m 600 "$previous" "$overlay.tmp"
    mv "$overlay.tmp" "$overlay"
    deploy
    rm "$pending"
}

if [[ -f "$pending" ]]; then
    rollback
fi

git -C "$repo" fetch --no-tags origin refs/heads/main
revision=$(git -C "$repo" rev-parse FETCH_HEAD)
if [[ -f "$state/revision" && $(cat "$state/revision") == "$revision" ]]; then
    exit 0
fi

scratch=$(mktemp -d "$state/build.XXXXXXXX")
trap 'rm -rf "$scratch"' EXIT
git -C "$repo" archive "$revision" | tar -x -C "$scratch"
test -f "$scratch/deploy/hostinger/Dockerfile"
image="bnb-links-app:git-$revision"
docker build --label "org.opencontainers.image.revision=$revision" \
    --tag "$image" --file "$scratch/deploy/hostinger/Dockerfile" "$scratch"

{
    echo "services:"
    for service in "${services[@]}"; do
        printf '  %s:\n    image: %s\n' "$service" "$image"
    done
} > "$candidate"

docker compose -f compose.yml -f compose.supabase.yml -f "$candidate" config --quiet
cp "$overlay" "$previous"
touch "$pending"
install -m 600 "$candidate" "$overlay.tmp"
mv "$overlay.tmp" "$overlay"

if deploy; then
    rm "$pending"
    printf '%s\n' "$revision" > "$state/revision.tmp"
    mv "$state/revision.tmp" "$state/revision"
    echo "Deployed $revision"
else
    rollback
    exit 1
fi
