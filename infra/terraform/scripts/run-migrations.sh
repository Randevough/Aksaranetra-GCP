#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 3 || -z "$1" || -z "$2" || ! "$3" =~ ^[a-z][a-z0-9-]*$ ]]; then
  echo "Usage: bash $0 PROJECT_ID ZONE VM_NAME" >&2
  exit 2
fi

project_id="$1"
zone="$2"
vm_name="$3"

command -v gcloud >/dev/null 2>&1 || {
  echo "gcloud is required to run the database migration." >&2
  exit 1
}

echo "Running database migration on ${vm_name} (${zone}) in ${project_id}..."
gcloud compute ssh "$vm_name" --project="$project_id" --zone="$zone" --tunnel-through-iap \
  --command='sudo docker exec -e MIGRATION_APPROVED=1 aksaranetra-backend-api /app/php-backend/docker/entrypoint.sh migrate'
echo "Database migration completed."
