#!/usr/bin/env bash
# Deploy the Streamlit dashboard (app/) to Cloud Run (ACTUAL cloud deployment).
#   ./scripts/deploy_cloudrun.sh          build from source with Cloud Build, deploy, print URL
#   ./scripts/deploy_cloudrun.sh delete   remove the service (after grading)
# The Atlas URI is copied from the local .env into Secret Manager without being printed.
set -euo pipefail
cd "$(dirname "$0")/.."
PROJECT="project-87dfb9d5-1269-40d5-a17"
REGION="us-east1"
SERVICE="nyc-demand-dashboard"
SECRET="nyc-mdb-uri"
G=(--project "$PROJECT")

if [[ "${1:-}" == "delete" ]]; then
  gcloud run services delete "$SERVICE" --region "$REGION" "${G[@]}" --quiet; exit 0
fi

gcloud services enable secretmanager.googleapis.com "${G[@]}"
URI=$(grep '^MDB_URI=' .env | cut -d= -f2- | tr -d '\n')
[[ -n "$URI" ]] || { echo "MDB_URI missing in .env"; exit 1; }
if gcloud secrets describe "$SECRET" "${G[@]}" >/dev/null 2>&1; then
  printf '%s' "$URI" | gcloud secrets versions add "$SECRET" --data-file=- "${G[@]}" >/dev/null
else
  printf '%s' "$URI" | gcloud secrets create "$SECRET" --data-file=- --replication-policy=automatic "${G[@]}" >/dev/null
fi
unset URI
echo "secret $SECRET updated (value not shown)"

NUM=$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')
gcloud secrets add-iam-policy-binding "$SECRET" "${G[@]}" \
  --member "serviceAccount:${NUM}-compute@developer.gserviceaccount.com" \
  --role roles/secretmanager.secretAccessor >/dev/null
echo "runtime service account can read the secret"

# Newer projects run Cloud Build as the default compute service account, which is no longer
# granted these roles automatically: push the image, write build logs, read the uploaded source.
for ROLE in roles/artifactregistry.writer roles/logging.logWriter roles/storage.objectViewer; do
  gcloud projects add-iam-policy-binding "$PROJECT" --condition=None \
    --member "serviceAccount:${NUM}-compute@developer.gserviceaccount.com" --role "$ROLE" >/dev/null
done
echo "build service account can push images and write logs"

gcloud run deploy "$SERVICE" --source app --region "$REGION" "${G[@]}" \
  --allow-unauthenticated --port 8080 --memory 1Gi --cpu 1 \
  --min-instances 0 --max-instances 2 --timeout 3600 \
  --set-secrets "MDB_URI=${SECRET}:latest" --set-env-vars "MDB_DB=nyc_demand" --quiet
URL=$(gcloud run services describe "$SERVICE" --region "$REGION" "${G[@]}" --format='value(status.url)')
echo "DASHBOARD_URL $URL"
curl -s -o /dev/null -w "health check: HTTP %{http_code}\n" "$URL/_stcore/health"
