#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="$1"
REGION="$2"
MIG_NAME="$3"
MAX_ATTEMPTS=80

command -v gcloud >/dev/null 2>&1 || {
  echo "gcloud is required to run the one-shot database migration." >&2
  exit 1
}

for ((attempt = 1; attempt <= MAX_ATTEMPTS; attempt++)); do
  instance_row="$(
    gcloud compute instance-groups managed list-instances "$MIG_NAME" \
      --project "$PROJECT_ID" \
      --region "$REGION" \
      --format='csv[no-heading](instance.basename(),instance.zone.basename())' \
      2>/dev/null | head -n 1 || true
  )"

  if [[ -n "$instance_row" ]]; then
    IFS=',' read -r instance_name instance_zone <<<"$instance_row"
    if gcloud compute ssh "$instance_name" \
      --project "$PROJECT_ID" \
      --zone "$instance_zone" \
      --tunnel-through-iap \
      --quiet \
      --command='sudo docker compose --project-directory /opt/aksaranetra -f /opt/aksaranetra/docker-compose.yml exec -T -e MIGRATION_APPROVED=1 backend-api /app/php-backend/docker/entrypoint.sh migrate'; then
      echo "Database migration completed on ${instance_name}."
      exit 0
    fi
  fi

  echo "Migration target is not ready yet (${attempt}/${MAX_ATTEMPTS}); retrying in 15 seconds..."
  sleep 15
done

echo "No MIG instance became ready for migration within 20 minutes." >&2
exit 1
