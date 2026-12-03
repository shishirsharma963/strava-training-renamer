#!/usr/bin/env bash
set -euo pipefail

cleanup() {
  unset STRAVA_CLIENT_ID STRAVA_CLIENT_SECRET STRAVA_REFRESH_TOKEN REPO || true
}
trap cleanup EXIT

for cmd in gh python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Error: '$cmd' is required. Install it and re-run." >&2
    exit 1
  fi
done

if ! gh auth status >/dev/null 2>&1; then
  echo "You're not logged into GitHub CLI yet. Running 'gh auth login'..."
  gh auth login
fi

REPO=$(gh repo view --json nameWithOwner -q .nameWithOwner)
echo "Target GitHub repo: ${REPO}"
echo ""
echo "Find your Client ID & Client Secret at: https://www.strava.com/settings/api"
echo "(Make sure Authorization Callback Domain is set to: localhost)"
echo ""

read -r -p "Strava Client ID: " STRAVA_CLIENT_ID
read -rs -p "Strava Client Secret (hidden): " STRAVA_CLIENT_SECRET
echo ""

export STRAVA_CLIENT_ID STRAVA_CLIENT_SECRET
STRAVA_REFRESH_TOKEN=$(python3 get_refresh_token.py --token-only)

echo "Uploading secrets to ${REPO}..."
printf "%s" "$STRAVA_CLIENT_ID" | gh secret set STRAVA_CLIENT_ID --repo "$REPO"
printf "%s" "$STRAVA_CLIENT_SECRET" | gh secret set STRAVA_CLIENT_SECRET --repo "$REPO"
printf "%s" "$STRAVA_REFRESH_TOKEN" | gh secret set STRAVA_REFRESH_TOKEN --repo "$REPO"

echo ""
echo "Running dry-run smoke test on GitHub Actions..."
gh workflow run rename-strava.yml --repo "$REPO" -f dry_run=true
sleep 4
RUN_ID=$(gh run list --repo "$REPO" --workflow rename-strava.yml --limit 1 --json databaseId -q '.[0].databaseId')
gh run watch "$RUN_ID" --repo "$REPO" --exit-status

echo ""
echo "Done! Your Strava renamer is live and verified on ${REPO}."
