#!/usr/bin/env bash
# Dataproc runner for the final project (ACTUAL cloud execution, not local).
#   ./scripts/dataproc.sh create | ingest | build | pull | status | delete
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT="project-87dfb9d5-1269-40d5-a17"
REGION="us-east1"
CLUSTER="nyc-demand"
GS="gs://${PROJECT}-adsp32030-east1/final"
YEAR="${YEAR:-2024}"
MONTHS="${MONTHS:-1-12}"
LOGS="data/out/dataproc"; mkdir -p "$LOGS"
G=(--project "$PROJECT" --region "$REGION")

case "${1:-}" in
  create)
    gcloud dataproc clusters create "$CLUSTER" "${G[@]}" --image-version 2.2-debian12 \
      --public-ip-address \
      --master-machine-type n2-standard-4 --master-boot-disk-size 100 \
      --num-workers 3 --worker-machine-type n2-standard-4 --worker-boot-disk-size 100 \
      --enable-component-gateway --max-idle 30m 2>&1 | tee "$LOGS/cluster_create.log" ;;
  ingest)
    gcloud storage cp data/raw/taxi_zone_lookup.csv "$GS/raw/taxi_zone_lookup.csv"
    gcloud dataproc jobs submit pyspark jobs/ingest.py --cluster "$CLUSTER" "${G[@]}" -- \
      --dest "$GS/raw" --year "$YEAR" --months "$MONTHS" 2>&1 | tee "$LOGS/ingest.log"
    gcloud storage du -s "$GS/raw" | tee -a "$LOGS/ingest.log" ;;
  build)
    gcloud dataproc jobs submit pyspark jobs/build_tables.py --cluster "$CLUSTER" "${G[@]}" -- \
      --raw "$GS/raw" --out "$GS" --year "$YEAR" --months "$MONTHS" 2>&1 | tee "$LOGS/build.log" ;;
  pull)   # small outputs only: summaries + the gold zone_hour table (~4.6M rows)
    gcloud storage cp -r "$GS/summaries" "$LOGS/"
    gcloud storage cp -r "$GS/gold/zone_hour_demand" "$LOGS/"
    gcloud storage du -s "$GS/raw" "$GS/silver" "$GS/gold" | tee "$LOGS/storage_sizes.txt" ;;
  status) gcloud dataproc clusters list "${G[@]}"; gcloud dataproc jobs list "${G[@]}" --limit 5 ;;
  delete) gcloud dataproc clusters delete "$CLUSTER" "${G[@]}" --quiet ;;
  *) echo "usage: $0 create|ingest|build|pull|status|delete"; exit 1 ;;
esac
