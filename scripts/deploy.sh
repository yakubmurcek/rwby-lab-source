#!/usr/bin/env bash
# Publishes the public edition (dist/) to Cloudflare as worker `rwby-lab` at rwby.jakubmurcek.com.
# The check rebuilds dist/ and refuses if the full script or clips would ship. Production: run on purpose only.
# Auth: CLOUDFLARE_API_TOKEN from the environment, else from `secrets`, else `wrangler login`.
# Roll back: npx wrangler rollback (previous upload), or npx wrangler delete to take the site down.
set -euo pipefail
cd "$(dirname "$0")/.."
npm run check
if [ -z "${CLOUDFLARE_API_TOKEN:-}" ] && command -v secrets >/dev/null; then
  CLOUDFLARE_API_TOKEN=$(secrets get CLOUDFLARE_API_TOKEN) && export CLOUDFLARE_API_TOKEN
fi
npx wrangler deploy

# A new version takes a few minutes to reach every edge: wait until the live page is this build, then check that
# the security headers and the private-file refusals hold in production.
site=https://rwby.jakubmurcek.com
want=$(sha256sum dist/index.html | cut -d' ' -f1)
for attempt in $(seq 1 30); do
  [ "$(curl -fsS "$site/" | sha256sum | cut -d' ' -f1)" = "$want" ] && break
  [ "$attempt" = 30 ] && { echo "deploy: live page still differs from dist/ after 5 minutes" >&2; exit 1; }
  sleep 10
done
curl -fsSI "$site/" | grep -qi '^content-security-policy:' || { echo "deploy: live page has no CSP header" >&2; exit 1; }
for private in data/lines.json js/private.js; do
  code=$(curl -s -o /dev/null -w '%{http_code}' "$site/$private")
  [ "$code" = 404 ] || { echo "deploy: $private answers $code, expected 404" >&2; exit 1; }
done
echo "deploy: live at $site, headers and private-file checks pass"

# The public source copy follows the live site (scripts/mirror.py refuses if anything private would ship).
# Only from the author's private repository: a clone of the public copy has no data/ to export from.
if [ -d data ]; then uv run python scripts/mirror.py --push; fi
