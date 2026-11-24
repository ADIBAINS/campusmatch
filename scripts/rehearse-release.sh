#!/usr/bin/env bash
set -euo pipefail
if [[ ${CAMPUSMATCH_PUBLIC_BUILD_NETWORK:-} != 1 || ${CAMPUSMATCH_PUBLIC_BUILD_MAX_USD:-} != 0 ]]; then
    echo "Set CAMPUSMATCH_PUBLIC_BUILD_NETWORK=1 and CAMPUSMATCH_PUBLIC_BUILD_MAX_USD=0 for public build dependencies." >&2
    exit 2
fi
export CAMPUSMATCH_DOMAIN=localhost
export SESSION_SECRET POSTGRES_PASSWORD CONTAINER_DATABASE_URL
CAMPUSMATCH_TAG=local-rehearsal
export CAMPUSMATCH_TAG
SESSION_SECRET=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
POSTGRES_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_hex(24))')
CONTAINER_DATABASE_URL="postgresql+psycopg://campusmatch:$POSTGRES_PASSWORD@db:5432/campusmatch"
project="campusmatch-p5-$$"
compose=(docker compose --project-name "$project" -f compose.yaml -f deploy/compose.https.yaml -f deploy/compose.rehearsal.yaml)
private=$(mktemp -d)
trap '"${compose[@]}" down --volumes >/dev/null; rm -rf -- "$private"' EXIT
out=.state/p5-rehearsal
mkdir -p "$out"
"${compose[@]}" config --quiet
"${compose[@]}" build api web
"${compose[@]}" up -d --wait db
"${compose[@]}" run --rm --no-deps migrate
"${compose[@]}" run --rm --no-deps api python -m campusmatch.cli seed
"${compose[@]}" up -d --no-build --wait

for _ in {1..30}; do
    if "${compose[@]}" cp caddy:/data/caddy/pki/authorities/local/root.crt "$private/root.crt" 2>/dev/null &&
        curl --silent --fail --cacert "$private/root.crt" https://localhost:8443/v1/health/ready > "$out/readiness.json"; then
        break
    fi
    sleep 1
done
curl --silent --fail --cacert "$private/root.crt" https://localhost:8443/v1/health/ready > "$out/readiness.json"
curl --silent --fail --cacert "$private/root.crt" https://localhost:8443/ > "$private/index.html"
rg -q 'CampusMatch' "$private/index.html"
curl --silent --fail --cacert "$private/root.crt" -X POST -H 'Origin: https://localhost:8443' \
    -D "$private/headers" -o /dev/null -c "$private/cookies" https://localhost:8443/v1/sessions
rg -qi '^set-cookie: campusmatch=.*httponly.*secure|^set-cookie: campusmatch=.*secure.*httponly' "$private/headers"
rg -qi '^x-campusmatch-trace: [0-9a-f]{32}' "$private/headers"
code=$(curl --silent --cacert "$private/root.crt" -o /dev/null -w '%{http_code}' -b "$private/cookies" \
    -X POST -H 'Origin: https://example.org' https://localhost:8443/v1/sessions)
test "$code" = 403
curl --silent --fail --cacert "$private/root.crt" -b "$private/cookies" \
    -H 'Origin: https://localhost:8443' -H 'Content-Type: application/json' \
    -d '{"criteria":{"query":"golang"}}' https://localhost:8443/v1/search > "$private/search.json"
python3 -c 'import json,sys; assert [card["id"] for card in json.load(open(sys.argv[1]))["cards"]] == ["B"]' "$private/search.json"

"${compose[@]}" exec -T db pg_dump -U campusmatch -d campusmatch -Fc > "$private/fixture.dump"
"${compose[@]}" exec -T db createdb -U campusmatch campusmatch_restore
"${compose[@]}" exec -T db pg_restore -U campusmatch -d campusmatch_restore --no-owner --exit-on-error < "$private/fixture.dump"
restored=$("${compose[@]}" exec -T db psql -U campusmatch -d campusmatch_restore -Atc 'SELECT count(*) FROM jobs')
test "$restored" = 9
evidence=$("${compose[@]}" exec -T db psql -U campusmatch -d campusmatch_restore -Atc 'SELECT count(*) FROM evidence')
test "$evidence" = 27
"${compose[@]}" exec -T db psql -U campusmatch -d campusmatch_restore -Atc 'SELECT version_num FROM alembic_version' > "$out/restored-version.txt"
printf 'Fixture HTTPS release passed. Secure and HttpOnly cookie, cross-origin 403, expected search result, %s restored postings and %s restored evidence spans.\n' "$restored" "$evidence" | tee "$out/result.txt"
