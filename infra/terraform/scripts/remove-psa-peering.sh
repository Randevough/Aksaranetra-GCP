#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="$1"
NETWORK_NAME="$2"

command -v gcloud >/dev/null 2>&1 || {
  echo "gcloud is required to remove the Private Service Access peering." >&2
  exit 1
}

mapfile -t peerings < <(
  gcloud compute networks peerings list \
    --project "$PROJECT_ID" \
    --network "$NETWORK_NAME" \
    --filter='peerNetwork:servicenetworking' \
    --format='value(name)'
)

for peering in "${peerings[@]}"; do
  [[ -z "$peering" ]] && continue
  gcloud compute networks peerings delete "$peering" \
    --project "$PROJECT_ID" \
    --network "$NETWORK_NAME" \
    --quiet
done
