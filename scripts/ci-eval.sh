#!/usr/bin/env bash
set -euo pipefail
export AGENT_MODE=fixture DATA_MODE=fixture OPENAI_API_KEY= PROVIDER_API_KEY=
base=$(git rev-parse --verify "${BASE_REF:-origin/main}^{commit}")
root=$PWD
work=$(mktemp -d)
trap 'git worktree remove --force "$work" >/dev/null' EXIT
git worktree add --quiet --detach "$work" "$base"
echo "Comparing offline fixture-vector eval with base $base"
# Use SQLite for both sides. Its private files avoid touching a migrated public
# schema when running the previous release's evaluation code.
(cd "$work" && PYTHONPATH=backend:. uv run --frozen python -m evals.run offline --database sqlite --output "$root/.state/p5-base")
make eval EVAL_ARGS='--database sqlite --output .state/p5-candidate'
.venv/bin/python -m evals.regression .state/p5-base/offline.json .state/p5-candidate/offline.json --margin "${NDCG_MARGIN:-0.02}"
