#!/usr/bin/env bash
# Stage an already tested formula on a candidate branch, then publish it through a
# pull request when the Maitai CI App token is available. Never pushes to main.
set -euo pipefail
: "${VERSION:?}" "${GITHUB_REPOSITORY:?}" "${GITHUB_STEP_SUMMARY:?}"
formula_hash=$(git hash-object Formula/continuum.rb)
branch="codex/continuum-${VERSION}-${formula_hash:0:12}"
git check-ref-format --branch "$branch" >/dev/null
if git ls-remote --exit-code --heads origin "refs/heads/${branch}" >/dev/null; then
  echo "Candidate ${branch} already exists."
else
  status=$?
  if [ "$status" -ne 2 ]; then
    echo "Could not inspect candidate branch; refusing to publish." >&2
    exit "$status"
  fi
  git switch -c "$branch"
  git add Formula/continuum.rb
  git -c user.name="github-actions[bot]" \
    -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
    commit -q -m "continuum ${VERSION}"
  git push origin "HEAD:refs/heads/${branch}"
fi
compare="https://github.com/${GITHUB_REPOSITORY}/compare/main...${branch}?expand=1"

if [ -z "${PUBLISH_TOKEN:-}" ]; then
  # GITHUB_TOKEN cannot create or approve pull requests here; leave it to a reviewer.
  printf '### Continuum %s ready for review\n\nThe candidate passed the macOS and Linux formula checks. [Open its pull request](%s). Merge after review to publish.\n' \
    "$VERSION" "$compare" >> "$GITHUB_STEP_SUMMARY"
  exit 0
fi

git fetch -q origin main "refs/heads/${branch}:refs/remotes/origin/${branch}"
head=$(git rev-parse "origin/${branch}")
# Publish only the formula that was tested, and only as a change to the formula.
if [ "$(git rev-parse "${head}:Formula/continuum.rb")" != "$formula_hash" ]; then
  echo "${branch} does not hold the tested formula; refusing to publish." >&2
  exit 1
fi
changed=$(git diff --name-only "origin/main...${head}")
if [ "$changed" != "Formula/continuum.rb" ]; then
  printf '%s changes more than the formula; refusing to publish:\n%s\n' "$branch" "$changed" >&2
  exit 1
fi
published=$(git show origin/main:Formula/continuum.rb 2>/dev/null \
  | sed -n 's#^  url ".*/party_continuum-\(.*\)\.tar\.gz"$#\1#p')
if [ -n "$published" ] && { [ "$published" = "$VERSION" ] \
    || [ "$(printf '%s\n%s\n' "$published" "$VERSION" | sort -V | tail -n1)" != "$VERSION" ]; }; then
  echo "main already publishes ${published}; refusing to publish ${VERSION}." >&2
  exit 1
fi

export GH_TOKEN="$PUBLISH_TOKEN"
pr=$(gh pr list --repo "$GITHUB_REPOSITORY" --head "$branch" --base main --state open \
  --json number --jq '.[0].number // empty')
if [ -z "$pr" ]; then
  url=$(gh pr create --repo "$GITHUB_REPOSITORY" --base main --head "$branch" \
    --title "continuum ${VERSION}" \
    --body "Formula for party-continuum ${VERSION}, tested on macOS and Linux by \`update\` run ${GITHUB_RUN_ID:-local}.")
  pr=${url##*/}
fi
# The ruleset lets only the publisher App bypass review, and only through a pull request.
gh pr merge "$pr" --repo "$GITHUB_REPOSITORY" --squash --admin --match-head-commit "$head" --delete-branch

# Candidates for this or older releases can no longer be published.
git ls-remote --heads origin 'codex/continuum-*' | awk '{print $2}' | sed 's#^refs/heads/##' \
  | while read -r stale; do
      version=$(printf '%s\n' "$stale" | sed -n 's#^codex/continuum-\(.*\)-[0-9a-f]\{12\}$#\1#p')
      [ -n "$version" ] || continue
      if [ "$(printf '%s\n%s\n' "$version" "$VERSION" | sort -V | tail -n1)" = "$VERSION" ]; then
        git push -q origin --delete "$stale" || echo "Could not delete ${stale}." >&2
      fi
    done
printf '### Continuum %s published\n\nMerged pull request #%s after the macOS and Linux formula checks passed.\n' \
  "$VERSION" "$pr" >> "$GITHUB_STEP_SUMMARY"
