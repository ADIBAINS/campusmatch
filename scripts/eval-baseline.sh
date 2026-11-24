#!/usr/bin/env bash
set -euo pipefail
commit=$(git rev-parse --verify "${1:?Provide a baseline git reference}^{commit}")
output=$(realpath -m "${2:-.state/ci-main}")
temporary=$(mktemp -d)
checkout="$temporary/base"
git worktree add --detach "$checkout" "$commit"
trap 'git worktree remove --force "$checkout"; rm -rf -- "$temporary"' EXIT
(
    cd "$checkout"
    export UV_PROJECT_ENVIRONMENT="$temporary/environment" DATA_MODE=fixture AGENT_MODE=fixture
    make eval EVAL_ARGS="--ranker keyword --ranker vector --ranker hybrid --output '$output'"
)
