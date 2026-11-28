#!/usr/bin/env bash
# Nightly job: store each shop's summary at 21:30 India time.
# Usage: PROJECT=... REGION=asia-south1 deploy/scheduler.sh
set -euo pipefail
: "${PROJECT:?set PROJECT}"
REGION="${REGION:-asia-south1}"
URL=$(gcloud run services describe munshi --project "$PROJECT" --region "$REGION" \
  --format 'value(status.url)')
TOKEN=$(gcloud secrets versions access latest --secret munshi-task-token --project "$PROJECT")

# The token travels in a header the job keeps in its settings, readable by project editors.
# For more than a prototype, switch to an OIDC token from a dedicated service account.
gcloud scheduler jobs create http munshi-nightly --project "$PROJECT" --location "$REGION" \
  --schedule "30 21 * * *" --time-zone "Asia/Kolkata" \
  --uri "$URL/tasks/daily" --http-method POST \
  --headers "X-Munshi-Task-Token=${TOKEN}" \
  --attempt-deadline 300s 2>/dev/null \
|| gcloud scheduler jobs update http munshi-nightly --project "$PROJECT" --location "$REGION" \
  --schedule "30 21 * * *" --time-zone "Asia/Kolkata" \
  --uri "$URL/tasks/daily" --http-method POST \
  --update-headers "X-Munshi-Task-Token=${TOKEN}"
echo "Nightly summary job set for 21:30 IST."
