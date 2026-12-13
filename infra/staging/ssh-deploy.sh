#!/usr/bin/env bash
set -euo pipefail
umask 077

project=linear-ellipse-513814-b9
zone=${STAGING_GCP_ZONE:?Set STAGING_GCP_ZONE}
[[ "$zone" =~ ^asia-southeast2-[a-c]$ ]]
vm=aksaranetra-staging
[[ ${GITHUB_SHA:-} =~ ^[0-9a-f]{40}$ ]]
[[ ${STAGING_SSH_HOST_KEY:-} =~ ^ssh-ed25519\ [A-Za-z0-9+/]+={0,2}$ ]]

directory=$(mktemp -d)
trap 'rm -f -- "$directory/key" "$directory/key.pub" "$directory/known_hosts"; rmdir -- "$directory"' EXIT
printf '%s %s\n' "$vm" "$STAGING_SSH_HOST_KEY" > "$directory/known_hosts"
ssh-keygen -q -t ed25519 -N '' -f "$directory/key"
gcloud compute os-login ssh-keys add --project="$project" --key-file="$directory/key.pub" --ttl=40m --quiet >/dev/null
login=$(gcloud compute os-login describe-profile --project="$project" --format='value(posixAccounts[0].username)')
[[ "$login" =~ ^[a-z_][a-z0-9_-]*$ ]]

ssh -F /dev/null -T -i "$directory/key" \
  -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes \
  -o "UserKnownHostsFile=$directory/known_hosts" -o GlobalKnownHostsFile=/dev/null \
  -o ServerAliveInterval=30 -o ServerAliveCountMax=4 \
  -o "ProxyCommand=gcloud compute start-iap-tunnel $vm %p --listen-on-stdin --project=$project --zone=$zone --quiet" \
  "$login@$vm" "set -e; tmp=\$(mktemp); trap 'rm -f -- \"\$tmp\"' EXIT; cat > \"\$tmp\"; chmod 755 \"\$tmp\"; sudo -n install -m 755 \"\$tmp\" /usr/local/sbin/aksaranetra-staging-deploy; sudo -n /usr/local/sbin/aksaranetra-staging-deploy $GITHUB_SHA" \
  < infra/staging/deploy-from-ci.sh
