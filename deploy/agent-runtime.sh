#!/usr/bin/env bash
# Deploy the text agent (a root agent and four specialists) to Agent Runtime on Gemini
# Enterprise Agent Platform, so it can be registered in the Gemini Enterprise app.
# Usage: PROJECT=... REGION=us-central1 deploy/agent-runtime.sh   (from the repository root)
# Update an existing agent in place (same id, so its Gemini Enterprise registration keeps
# working): AGENT_ENGINE_ID=<the number at the end of its name> deploy/agent-runtime.sh
#
# The deployed agent's settings come from .env.agent-runtime at the repository root. Git ignores
# it, so the model id never enters the repository:
#   GOOGLE_GENAI_USE_VERTEXAI=TRUE
#   MUNSHI_TEXT_MODEL=<a Gemini text model id available in REGION>
#   MUNSHI_STORE=firestore
#   MUNSHI_MODEL_LOCATION=global            (only if the model answers in global but not in REGION;
#                                            python -m scripts.check_models shows which)
#   MUNSHI_FIRESTORE_PROJECT=<project id>   (Agent Runtime names the project by its number,
#                                            and Firestore finds no database by number)
# Its dependencies come from munshi/requirements.txt, which the deploy packages with the agent.
# Pass the settings file by its full path: ADK reads it from inside its own temporary folder, so
# a relative path silently finds nothing (the deploy log then has no "Reading environment
# variables" line, and the agent stops at start with MUNSHI_TEXT_MODEL not set).
# Once, on the computer you deploy from: pip install -r requirements-deploy.txt
set -euo pipefail
: "${PROJECT:?set PROJECT}" "${REGION:?set REGION}"
test -f .env.agent-runtime || { echo "Create .env.agent-runtime first (see above)."; exit 1; }
adk deploy agent_engine --project "$PROJECT" --region "$REGION" \
  --display_name "Munshi" \
  --description "Clerk for small shops: khata, catalogue and website, reminders, summary." \
  --env_file "$(pwd)/.env.agent-runtime" \
  ${AGENT_ENGINE_ID:+--agent_engine_id "$AGENT_ENGINE_ID"} \
  munshi

# The agent runs as the Agent Platform service agent: let it read and write shops in Firestore.
NUM=$(gcloud projects describe "$PROJECT" --format 'value(projectNumber)')
gcloud projects add-iam-policy-binding "$PROJECT" \
  --member "serviceAccount:service-${NUM}@gcp-sa-aiplatform-re.iam.gserviceaccount.com" \
  --role roles/datastore.user --condition None --quiet >/dev/null
cat <<'NEXT'

Next, in the Google Cloud console:
1. Gemini Enterprise > your app > Agents > Add agent > custom agent via Agent Runtime.
2. Pick the Munshi agent just deployed, name it, and save.
3. In the Gemini Enterprise app each signed-in person gets their own shop (the shop id is their
   user id). Try: "Kavita ne 300 ka saaman liya", then "haan", then "aaj ka hisaab batao".
NEXT
