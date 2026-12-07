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
  instances="$(
    gcloud compute instance-groups managed list-instances "$MIG_NAME" \
      --project "$PROJECT_ID" \
      --region "$REGION" \
      --filter='instanceStatus=RUNNING' \
      --format='value(instance)'
  )"

  while IFS= read -r instance_url; do
    [[ "$instance_url" =~ (^|/)zones/([a-z0-9-]+)/instances/([a-z0-9-]+)$ ]] || continue
    instance_zone="${BASH_REMATCH[2]}"
    instance_name="${BASH_REMATCH[3]}"

    if gcloud compute ssh "$instance_name" \
      --project "$PROJECT_ID" \
      --zone "$instance_zone" \
      --tunnel-through-iap \
      --quiet \
      --command='sudo docker compose --project-directory /opt/aksaranetra -f /opt/aksaranetra/docker-compose.yml exec -T -e MIGRATION_APPROVED=1 backend-api /app/php-backend/docker/entrypoint.sh migrate'; then
      echo "Database migration completed on ${instance_name}."
      exit 0
    fi
  done <<< "$instances"

  echo "Migration target is not ready yet (${attempt}/${MAX_ATTEMPTS}); retrying in 15 seconds..."
  sleep 15
done

echo "Database migration did not succeed after ${MAX_ATTEMPTS} attempts. Check the MIG and SSH logs above." >&2
exit 1
