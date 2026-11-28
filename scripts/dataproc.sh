#!/usr/bin/env bash
# Dataproc runner for the final project (ACTUAL cloud execution, not local).
#   ./scripts/dataproc.sh create | ingest | weather | build | pull | status | delete
# Env vars:
#   YEAR, MONTHS     ingest one year (default 2024, 1-12)
#   START, END       build a continuous month range (default 2023-01 .. 2025-12)
#   OUT              output prefix (default $GS; use e.g. $GS/bench/single for timing runs)
#   CLUSTER          cluster name (default nyc-demand)
#   WORKERS          worker count for create (default 3); SINGLE=1 creates a single-node cluster
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT="project-87dfb9d5-1269-40d5-a17"
REGION="us-east1"
CLUSTER="${CLUSTER:-nyc-demand}"
GS="gs://${PROJECT}-adsp32030-east1/final"
YEAR="${YEAR:-2024}"
MONTHS="${MONTHS:-1-12}"
START="${START:-2023-01}"
END="${END:-2025-12}"
OUT="${OUT:-$GS}"
WORKERS="${WORKERS:-3}"
LOGS="data/out/dataproc"; mkdir -p "$LOGS"
G=(--project "$PROJECT" --region "$REGION")

case "${1:-}" in
  create)
    if [[ "${SINGLE:-0}" == "1" ]]; then
      SHAPE=(--single-node)
    else
      SHAPE=(--num-workers "$WORKERS" --worker-machine-type n2-standard-4 --worker-boot-disk-size 100)
    fi
    gcloud dataproc clusters create "$CLUSTER" "${G[@]}" --image-version 2.2-debian12 \
      --public-ip-address \
      --master-machine-type n2-standard-4 --master-boot-disk-size 100 \
      "${SHAPE[@]}" \
      --properties "dataproc:pip.packages=pymongo==4.10.1" \
      --enable-component-gateway --max-idle 30m 2>&1 | tee "$LOGS/cluster_create_${CLUSTER}.log" ;;
  ingest)
    gcloud storage cp data/raw/taxi_zone_lookup.csv "$GS/raw/taxi_zone_lookup.csv"
    gcloud dataproc jobs submit pyspark jobs/ingest.py --cluster "$CLUSTER" "${G[@]}" -- \
      --dest "$GS/raw" --year "$YEAR" --months "$MONTHS" 2>&1 | tee "$LOGS/ingest_${YEAR}.log"
    gcloud storage du -s "$GS/raw" | tee -a "$LOGS/ingest_${YEAR}.log" ;;
  weather)   # second source: small CSV fetched on the laptop, then copied to GCS raw/
    .venv/bin/python jobs/ingest_weather.py --start "${START}-01" --end "$(date -j -v+1m -v-1d -f %Y-%m-%d "${END}-01" +%Y-%m-%d)" \
      --out data/raw/weather/nyc_weather_hourly.csv
    gcloud storage cp data/raw/weather/nyc_weather_hourly.csv "$GS/raw/weather/nyc_weather_hourly.csv" ;;
  build)
    gcloud dataproc jobs submit pyspark jobs/build_tables.py --cluster "$CLUSTER" "${G[@]}" -- \
      --raw "$GS/raw" --out "$OUT" --start "$START" --end "$END" \
      --weather "$GS/raw/weather/nyc_weather_hourly.csv" 2>&1 | tee "$LOGS/build_${CLUSTER}_${START}_${END}.log" ;;
  train)    # MLlib model + forecasts + hotspots on the gold tables (extra args pass through)
    shift
    gcloud dataproc jobs submit pyspark jobs/train_model.py --cluster "$CLUSTER" "${G[@]}" -- \
      --out "$OUT" "$@" 2>&1 | tee "$LOGS/train_${CLUSTER}.log" ;;
  queries)  # queries/*.sql on the gold tables; results also copied into the repo (small CSVs)
    gcloud dataproc jobs submit pyspark jobs/run_queries.py --cluster "$CLUSTER" "${G[@]}" \
      --files "$(ls queries/q*.sql | paste -sd, -)" -- --out "$OUT" 2>&1 | tee "$LOGS/queries.log"
    mkdir -p queries/results
    # only the qN_* result folders (GCS can also list a placeholder object for the parent "folder")
    for d in $(gcloud storage ls "$OUT/summaries/queries/" | grep -E '/q[0-9]+_[^/]+/$'); do
      n=$(basename "$d"); gcloud storage cat "${d}part-*.csv" > "queries/results/$n.csv"; done ;;
  export)   # gold -> MongoDB-shaped JSON lines (Spark), then copy to the laptop for load_mongo.py
    gcloud dataproc jobs submit pyspark jobs/export_serving.py --cluster "$CLUSTER" "${G[@]}" -- \
      --out "$OUT" 2>&1 | tee "$LOGS/export.log"
    rm -rf data/out/serving && mkdir -p data/out
    gcloud storage cp -r "$OUT/serving" data/out/
    du -sh data/out/serving/* ;;
  stream)   # live demo: replay real trips into landing/ while Structured Streaming forecasts each next hour
    REPLAY_START="${REPLAY_START:-2025-12-20 16:00:00}"; HOURS="${HOURS:-8}"; SLEEP="${SLEEP:-30}"
    gcloud storage rm -r "$OUT/live" "$OUT/landing" -q 2>/dev/null || true      # fresh checkpoint + feed
    gcloud storage cp .env "$GS/secrets/mongo.env" -q                           # private bucket; removed below
    gcloud dataproc jobs submit pyspark jobs/replay.py --cluster "$CLUSTER" "${G[@]}" --async -- \
      --out "$OUT" --landing "$OUT/landing" --start "$REPLAY_START" --hours "$HOURS" --sleep-sec "$SLEEP"
    gcloud dataproc jobs submit pyspark jobs/stream_forecast.py --cluster "$CLUSTER" "${G[@]}" \
      --py-files jobs/train_model.py -- --out "$OUT" --landing "$OUT/landing" \
      --replay-start "$REPLAY_START" --mongo-env-gcs "$GS/secrets/mongo.env" \
      --trigger-sec 20 --max-minutes "${MAX_MIN:-12}" 2>&1 | tee "$LOGS/stream.log" | grep --line-buffered -E "STREAM_|Error|ERROR" || true
    gcloud storage rm "$GS/secrets/mongo.env" -q ;;
  metrics)  # Spark History Server -> GCS JSON (run before delete)
    gcloud dataproc jobs submit pyspark jobs/collect_metrics.py --cluster "$CLUSTER" "${G[@]}" -- \
      --history "http://${CLUSTER}-m:18080" --out "$GS/metrics/${CLUSTER}.json" --label "$CLUSTER" \
      2>&1 | tee "$LOGS/metrics_${CLUSTER}.log" ;;
  pull)   # small outputs only: summaries + the gold zone_hour table (~4.6M rows)
    gcloud storage cp -r "$GS/summaries" "$LOGS/"
    gcloud storage cp -r "$GS/gold/zone_hour_demand" "$LOGS/"
    gcloud storage du -s "$GS/raw" "$GS/silver" "$GS/gold" | tee "$LOGS/storage_sizes.txt" ;;
  status) gcloud dataproc clusters list "${G[@]}"; gcloud dataproc jobs list "${G[@]}" --limit 5 ;;
  delete) gcloud dataproc clusters delete "$CLUSTER" "${G[@]}" --quiet ;;
  *) echo "usage: $0 create|ingest|weather|build|train|queries|export|stream|metrics|pull|status|delete"; exit 1 ;;
esac
