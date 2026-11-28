---
name: validate-pipeline
description: Validate a Spark transformation locally before trusting it at scale — hand-checked fixture, independent reimplementation, combiner check.
---

# Validating a transformation

1. **Hand-checked fixture** (`tests/`): a dozen rows that exercise every rule (each reject
   reason, hour boundary, zero-filled hour, lag across a year boundary, holiday, weather join,
   hotspot threshold edge cases). Write the expected values in the docstring *before* running.
2. **Independent reimplementation** (`scripts/local_checks.py`): recompute the gold table with
   pandas on one real month and compare every cell (outer merge → 0 mismatches expected).
3. **Combiner check**: same aggregation with `reduceByKey` (map-side combine) and `groupByKey`
   (none); results must be identical; record shuffle bytes from the Spark UI.
4. **Cross-engine check**: same metric in Spark SQL and in a MongoDB aggregation pipeline
   (`scripts/load_mongo.py crosscheck`), 0 differences expected.
5. **Live vs batch**: features computed by the streaming path must equal the batch features
   for the same hours.
6. Run `.venv/bin/python -m pytest tests -q`; report the count of passing tests.
