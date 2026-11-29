#!/usr/bin/env bash
# Build and deploy the voice server, the owner's screen and the shop websites to Cloud Run.
# Usage: PROJECT=... REGION=asia-south1 LIVE_MODEL=<gemini live model id> \
#        MODEL_LOCATION=<region where that model runs> [SHEET_ID=...] \
#        [DEMO_VIDEO=<another demo video>] [APP_LINK=/app?shop=<id>&key=<key>] deploy/cloud-run.sh
# Without DEMO_VIDEO the landing page plays the published demo (munshi/config.py). APP_LINK sends
# the landing page's "Open the app" buttons into that shop, for everyone who sees the page.
set -euo pipefail
: "${PROJECT:?set PROJECT}" "${LIVE_MODEL:?set LIVE_MODEL}" "${MODEL_LOCATION:?set MODEL_LOCATION}"
REGION="${REGION:-asia-south1}"
SA="munshi-run@${PROJECT}.iam.gserviceaccount.com"

# One instance: each instance keeps the shops it serves in memory between saves, so a second
# instance could hold a stale copy. Moving that cache out is the step before scaling out.
gcloud run deploy munshi --project "$PROJECT" --region "$REGION" --source . \
  --service-account "$SA" --allow-unauthenticated \
  --min-instances 0 --max-instances 1 --concurrency 40 --timeout 3600 --session-affinity \
  --cpu 1 --memory 1Gi \
  --set-env-vars "MUNSHI_STORE=firestore,GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=${PROJECT},GOOGLE_CLOUD_LOCATION=${MODEL_LOCATION},MUNSHI_LIVE_MODEL=${LIVE_MODEL},MUNSHI_SHEET_ID=${SHEET_ID:-}${DEMO_VIDEO:+,MUNSHI_DEMO_VIDEO=${DEMO_VIDEO}}${APP_LINK:+,MUNSHI_APP_LINK=${APP_LINK}}" \
  --set-secrets "MUNSHI_OWNER_KEY=munshi-owner-key:latest,MUNSHI_TASK_TOKEN=munshi-task-token:latest"

URL=$(gcloud run services describe munshi --project "$PROJECT" --region "$REGION" \
  --format 'value(status.url)')
echo
echo "Landing page:   $URL/"
echo "Shop website:   $URL/shop/demo"
echo
echo "Make the owner link for the demo shop (and one per real shop) from your laptop:"
echo "  MUNSHI_STORE=firestore GOOGLE_CLOUD_PROJECT=$PROJECT \\"
echo "    python -m scripts.shop_key demo --reset-demo --base-url $URL"
