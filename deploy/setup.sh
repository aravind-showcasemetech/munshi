#!/usr/bin/env bash
# One-time Google Cloud setup for Munshi: APIs, Firestore, a service account, two secrets.
# Usage: PROJECT=my-munshi-project REGION=asia-south1 deploy/setup.sh
set -euo pipefail
: "${PROJECT:?set PROJECT}"
REGION="${REGION:-asia-south1}"
SA="munshi-run@${PROJECT}.iam.gserviceaccount.com"

gcloud services enable --project "$PROJECT" \
  run.googleapis.com aiplatform.googleapis.com firestore.googleapis.com sheets.googleapis.com \
  cloudscheduler.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com

# Shop data lives in Firestore, in India.
gcloud firestore databases create --project "$PROJECT" --location "$REGION" 2>/dev/null \
  || echo "Firestore database already exists."

gcloud iam service-accounts create munshi-run --project "$PROJECT" \
  --display-name "Munshi on Cloud Run" 2>/dev/null || echo "Service account already exists."
for role in roles/aiplatform.user roles/datastore.user roles/secretmanager.secretAccessor \
            roles/logging.logWriter; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:$SA" \
    --role "$role" --condition None --quiet >/dev/null
done

# The owner key (for the owner's screen) and the nightly job's token. Random, never typed.
for secret in munshi-owner-key munshi-task-token; do
  if ! gcloud secrets describe "$secret" --project "$PROJECT" >/dev/null 2>&1; then
    openssl rand -hex 24 | gcloud secrets create "$secret" --project "$PROJECT" \
      --replication-policy automatic --data-file=-
  fi
done

echo
echo "Done. To mirror a shop's khata to a Google Sheet, share the sheet with:"
echo "  $SA  (Editor)"
echo "and pass its id as SHEET_ID to deploy/cloud-run.sh."
