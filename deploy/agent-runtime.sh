#!/usr/bin/env bash
# Deploy the text agent (a root agent and four specialists) to Agent Runtime on Gemini
# Enterprise Agent Platform, so it can be registered in the Gemini Enterprise app.
# Usage: PROJECT=... REGION=<agent runtime region> deploy/agent-runtime.sh
#
# Before running: put these in munshi/.env (the deploy packages that folder):
#   MUNSHI_TEXT_MODEL=<gemini text model id>
#   MUNSHI_STORE=firestore
# Flags change between ADK versions: check `adk deploy agent_engine --help` first.
set -euo pipefail
: "${PROJECT:?set PROJECT}" "${REGION:?set REGION}"
adk deploy agent_engine --project "$PROJECT" --region "$REGION" \
  --display_name "Munshi" \
  --description "Clerk for small shops: khata, catalogue and website, reminders, summary." \
  munshi
cat <<'NEXT'

Next, in the Google Cloud console:
1. Gemini Enterprise > your app > Agents > Add agent > custom agent via Agent Runtime.
2. Pick the Munshi agent just deployed, name it, and save.
3. To keep voice conversations in Agent Platform Sessions and Memory Bank too, set
   MUNSHI_AGENT_ENGINE_ID to its id on the Cloud Run service and redeploy.
NEXT
