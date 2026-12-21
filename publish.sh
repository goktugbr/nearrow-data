#!/usr/bin/env bash
# Publishes one sub-folder of a built site to the gh-pages branch of THIS repo as a single
# history-less commit. Other sub-folders (e.g. pharmacy/, written by another job) are kept.
# Uses the temporary GITHUB_TOKEN that Actions creates for each run; no stored secret.
# Aborts if anything key-like is found in the output.
set -euo pipefail
SITE="$1"; SUB="$2"
REPO="https://x-access-token:${GITHUB_TOKEN}@github.com/${GITHUB_REPOSITORY}.git"

if grep -rIlE '(apiKey=|api_key|BEGIN [A-Z ]*PRIVATE KEY|ghp_[A-Za-z0-9]{20}|github_pat_)' "$SITE"; then
  echo "::error::key-like text found in output, not publishing"; exit 1
fi

for attempt in 1 2 3 4 5; do
  rm -rf old out
  git clone -q --depth 1 --branch gh-pages "$REPO" old 2>/dev/null || mkdir -p old
  base=$(git -C old rev-parse HEAD 2>/dev/null || echo "")
  mkdir -p out
  rsync -a --exclude .git --exclude "/$SUB/" old/ out/
  rsync -a --delete "$SITE/$SUB/" "out/$SUB/"
  touch out/.nojekyll
  cd out
  git init -q -b gh-pages
  git config user.name "nearrow-bot"
  git config user.email "nearrow-bot@users.noreply.github.com"
  git add -A
  git commit -q -m "data $(date -u +%F) ($SUB)"
  git remote add origin "$REPO"
  # only replace gh-pages if nobody else published since we cloned it
  if [ -n "$base" ]; then lease="--force-with-lease=gh-pages:$base"; else lease="--force"; fi
  if git push -q $lease origin gh-pages; then cd ..; echo "published $SUB"; exit 0; fi
  cd ..; echo "gh-pages changed meanwhile, retrying ($attempt)"; sleep $((attempt * 20))
done
echo "::error::could not publish"; exit 1
