#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${GCP_PROJECT_ID:-linear-ellipse-513814-b9}"
REGION="${GCP_REGION:-asia-southeast2}"
TF_DIR="${TF_DIR:-.}"
REQUIRED_APIS=(
  "monitoring.googleapis.com"
  "logging.googleapis.com"
  "compute.googleapis.com"
  "sqladmin.googleapis.com"
)

echo "[1/6] Validating CLI prerequisites..."
for bin in gcloud terraform; do
  if ! command -v "${bin}" >/dev/null 2>&1; then
    echo "ERROR: Required binary '${bin}' not found in PATH." >&2
    exit 1
  fi
done

ACTIVE_ACCOUNT="$(gcloud auth list --filter=status:ACTIVE --format='value(account)' | head -n 1)"
if [[ -z "${ACTIVE_ACCOUNT}" ]]; then
  echo "ERROR: No active gcloud account. Run: gcloud auth login && gcloud auth application-default login" >&2
  exit 1
fi
echo "Authenticated as: ${ACTIVE_ACCOUNT} (Project: ${PROJECT_ID})"

echo "[2/6] Enabling required GCP observability APIs..."
gcloud services enable "${REQUIRED_APIS[@]}" --project="${PROJECT_ID}" --quiet

echo "[3/6] Checking Regional MIG nodes (aksaranetra-rmig) for Google Cloud Ops Agent status..."
RMIG_NODES="$(gcloud compute instance-groups managed list-instances aksaranetra-rmig --region="${REGION}" --project="${PROJECT_ID}" --format='value(instance.basename(),instanceStatus)' 2>/dev/null || true)"
if [[ -z "${RMIG_NODES}" ]]; then
  echo "WARN: No instances found in aksaranetra-rmig (${REGION}) or RMIG inaccessible."
else
  echo "Verified aksaranetra-rmig nodes (${REGION}):"
  echo "${RMIG_NODES}"
  echo "Ensure google-cloud-ops-agent is active on aksaranetra-node-* instances for memory metrics."
fi

if [[ ! -f "${TF_DIR}/terraform.tfvars" ]]; then
  echo "ERROR: ${TF_DIR}/terraform.tfvars missing. Create it with sysadmin_email and webhook_url." >&2
  exit 1
fi

echo "[4/6] Running Terraform init, format check, and validation..."
pushd "${TF_DIR}" >/dev/null
terraform init -upgrade
terraform fmt -check -recursive
terraform validate

echo "[5/6] Generating execution plan..."
terraform plan -out=monitoring.tfplan

read -r -p "Apply monitoring.tfplan to project ${PROJECT_ID}? [y/N]: " confirm
if [[ "${confirm}" != "y" && "${confirm}" != "Y" ]]; then
  echo "Aborted by user. Removing plan file."
  rm -f monitoring.tfplan
  popd >/dev/null
  exit 0
fi

echo "[6/6] Applying Terraform observability stack..."
terraform apply monitoring.tfplan
rm -f monitoring.tfplan
popd >/dev/null
echo "SUCCESS: AksaraNetra Cloud Monitoring stack deployed."
