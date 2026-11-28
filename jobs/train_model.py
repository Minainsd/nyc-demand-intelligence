"""
Step 2: next-hour pickup forecast with Spark MLlib, evaluated against naive baselines, plus
hotspot flags. Runs on Dataproc (gs:// paths) or locally for a smoke test.

Input : {out}/gold/features_zone_hour, {out}/gold/dim_zone   (from build_tables.py)
Output: {out}/gold/forecasts       one row per service x zone x hour in the test period
        {out}/gold/hotspots        test-period zone-hours flagged as hotspots (actual and/or predicted)
        {out}/models/<version>/    fitted PipelineModels (used by the streaming job)
        {out}/summaries/model_metrics/   JSON: overall + per service / borough / hour metrics

Time split (no shuffling; every feature uses only earlier hours, see build_tables.py):
    train  [first usable hour, --train-end)
    valid  [--train-end, --valid-end)     model comparison / sanity, not refit
    test   [--valid-end, --test-end)      reported numbers

Zone target encoding = mean pickups per (service, zone, hour_of_day) over the TRAIN period only.

Hotspot rule (per service x zone x hour):
    ref_mean, ref_std = mean / population std of the same hour in the previous 8 weeks (lags 168 h .. 1344 h)
    hotspot  <=>  value > ref_mean + 2 * ref_std  AND  value >= MIN_HOTSPOT_PICKUPS
    "actual hotspot" uses the observed pickups; "predicted hotspot" uses the GBT forecast.
"""
import argparse
import json
import time

from pyspark.ml import Pipeline
from pyspark.ml.feature import VectorAssembler
from pyspark.ml.regression import GBTRegressor, LinearRegression
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

MIN_HOTSPOT_PICKUPS = 10
REF_WEEKS = 8
CONGESTION_PRICING_START = "2025-01-05 00:00:00"   # Manhattan CBD toll start

BASE_FEATURES = ["lag_1h", "lag_2h", "lag_24h", "lag_168h", "roll_mean_24h", "same_hour_mean_4w",
                 "hour_of_day", "dow", "month", "is_weekend_i", "is_holiday_i", "is_day_before_holiday_i",
                 "is_day_after_holiday_i", "after_congestion_pricing_i", "service_i", "zone_hour_te",
                 "zone_te"]
WEATHER_FEATURES = ["temp_c", "precip_mm", "snow_cm", "wind_kmh", "is_rain_i"]


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--train-end", default="2024-10-01 00:00:00")
    p.add_argument("--valid-end", default="2025-01-01 00:00:00")
    p.add_argument("--test-end", default="2026-01-01 00:00:00")
    p.add_argument("--train-frac", type=float, default=1.0, help="row sample of the train set")
    p.add_argument("--gbt-iter", type=int, default=60)
    p.add_argument("--gbt-depth", type=int, default=6)
    p.add_argument("--version", default="gbt_v1")
    p.add_argument("--master", default=None)
    return p.parse_args()


def hotspot_reference(feats: DataFrame) -> DataFrame:
    """Add ref_mean / ref_std from the same hour of the previous REF_WEEKS weeks."""
    w = Window.partitionBy("service", "pu_zone").orderBy("pickup_hour")
    lags = [F.lag("pickups", 168 * k).over(w) for k in range(1, REF_WEEKS + 1)]
    df = feats.select("*", *[l.alias(f"_w{k}") for k, l in enumerate(lags, 1)])
    cols = [F.col(f"_w{k}") for k in range(1, REF_WEEKS + 1)]
    mean = sum(cols) / float(REF_WEEKS)
    var = sum((c - mean) * (c - mean) for c in cols) / float(REF_WEEKS)
    return (df.withColumn("ref_mean", mean).withColumn("ref_std", F.sqrt(var))
              .drop(*[f"_w{k}" for k in range(1, REF_WEEKS + 1)]))


def is_hotspot(value_col):
    return ((F.col(value_col) > F.col("ref_mean") + 2 * F.col("ref_std"))
            & (F.col(value_col) >= MIN_HOTSPOT_PICKUPS))


def metrics(df: DataFrame, pred_cols, by=None):
    """MAE / RMSE for each prediction column (and mean actual), optionally grouped."""
    aggs = [F.count("*").alias("n"), F.avg("pickups").alias("mean_actual")]
    for c in pred_cols:
        aggs += [F.avg(F.abs(F.col("pickups") - F.col(c))).alias(f"mae_{c}"),
                 F.sqrt(F.avg((F.col("pickups") - F.col(c)) ** 2)).alias(f"rmse_{c}")]
    g = df.groupBy(*by) if by else df
    rows = [r.asDict() for r in g.agg(*aggs).collect()]
    return sorted(rows, key=lambda r: tuple(str(r[b]) for b in (by or [])))


def main():
    a = parse_args()
    b = SparkSession.builder.appName("nyc-demand-train-model")
    if a.master:
        b = b.master(a.master)
    spark = b.config("spark.sql.session.timeZone", "UTC").getOrCreate()
    t0 = time.time()

    zones = spark.read.parquet(f"{a.out}/gold/dim_zone")
    raw = hotspot_reference(spark.read.parquet(f"{a.out}/gold/features_zone_hour"))
    df = (raw.filter(F.col("same_hour_mean_4w").isNotNull())          # needs 4 weeks of history
             .withColumn("service_i", (F.col("service") == "fhvhv").cast("int"))
             .withColumn("after_congestion_pricing_i",
                         (F.col("pickup_hour") >= F.lit(CONGESTION_PRICING_START).cast("timestamp")).cast("int"))
             .withColumn("is_weekend_i", F.col("is_weekend").cast("int"))
             .withColumn("is_holiday_i", F.col("is_holiday").cast("int"))
             .withColumn("is_day_before_holiday_i", F.col("is_day_before_holiday").cast("int"))
             .withColumn("is_day_after_holiday_i", F.col("is_day_after_holiday").cast("int"))
             .withColumn("is_rain_i", F.col("is_rain").cast("int")))
    ts = lambda s: F.lit(s).cast("timestamp")
    split = (F.when(F.col("pickup_hour") < ts(a.train_end), "train")
              .when(F.col("pickup_hour") < ts(a.valid_end), "valid")
              .when(F.col("pickup_hour") < ts(a.test_end), "test"))
    df = df.withColumn("split", split).filter(F.col("split").isNotNull())

    # Target encodings from TRAIN only (no peeking at valid/test).
    tr = df.filter(F.col("split") == "train")
    te_zh = tr.groupBy("service", "pu_zone", "hour_of_day").agg(F.avg("pickups").alias("zone_hour_te"))
    te_z = tr.groupBy("service", "pu_zone").agg(F.avg("pickups").alias("zone_te"))
    df = (df.join(F.broadcast(te_zh), ["service", "pu_zone", "hour_of_day"], "left")
            .join(F.broadcast(te_z), ["service", "pu_zone"], "left")
            .fillna({"zone_hour_te": 0.0, "zone_te": 0.0}))
    has_weather = df.filter(F.col("temp_c").isNotNull()).limit(1).count() == 1
    df = df.fillna(0.0, subset=WEATHER_FEATURES)
    df = df.cache()

    counts = {s: c for s, c in df.groupBy("split").count().collect()}
    train = df.filter(F.col("split") == "train")
    if a.train_frac < 1.0:
        train = train.sample(fraction=a.train_frac, seed=42)

    def gbt(features, name):
        asm = VectorAssembler(inputCols=features, outputCol=f"f_{name}", handleInvalid="keep")
        reg = GBTRegressor(featuresCol=f"f_{name}", labelCol="pickups", predictionCol=name,
                           maxIter=a.gbt_iter, maxDepth=a.gbt_depth, stepSize=0.1, subsamplingRate=0.8,
                           maxBins=64, seed=42)
        return Pipeline(stages=[asm, reg])

    models, fit_sec = {}, {}
    specs = {"gbt": (gbt, BASE_FEATURES + WEATHER_FEATURES),
             "gbt_noweather": (gbt, BASE_FEATURES)}
    for name, (mk, feats) in specs.items():
        t = time.time()
        models[name] = mk(feats, name).fit(train)
        fit_sec[name] = round(time.time() - t, 1)
    t = time.time()
    lin = Pipeline(stages=[VectorAssembler(inputCols=BASE_FEATURES + WEATHER_FEATURES, outputCol="f_lin",
                                           handleInvalid="keep"),
                           LinearRegression(featuresCol="f_lin", labelCol="pickups", predictionCol="linreg",
                                            regParam=0.01)])
    models["linreg"] = lin.fit(train)
    fit_sec["linreg"] = round(time.time() - t, 1)
    for name, m in models.items():
        m.write().overwrite().save(f"{a.out}/models/{a.version}/{name}")

    ev = df.filter(F.col("split").isin("valid", "test"))
    for m in models.values():
        ev = m.transform(ev)
    clip = lambda c: F.greatest(F.col(c), F.lit(0.0))                 # counts cannot be negative
    ev = (ev.withColumn("gbt", clip("gbt")).withColumn("gbt_noweather", clip("gbt_noweather"))
            .withColumn("linreg", clip("linreg"))
            .withColumn("hotspot_actual", is_hotspot("pickups"))
            .withColumn("hotspot_pred", is_hotspot("gbt")))
    preds = ["gbt", "gbt_noweather", "linreg", "lag_1h", "lag_24h", "lag_168h", "same_hour_mean_4w"]
    keep = ["service", "pu_zone", "pickup_hour", "split", "pickups", *preds, "ref_mean", "ref_std",
            "hotspot_actual", "hotspot_pred", "hour_of_day", "dow", "is_holiday", "is_rain", "precip_mm"]
    out = ev.select(*keep).withColumn("model_version", F.lit(a.version))
    out.write.mode("overwrite").partitionBy("split").parquet(f"{a.out}/gold/forecasts")
    out = spark.read.parquet(f"{a.out}/gold/forecasts")
    test = out.filter(F.col("split") == "test").join(
        zones.select(F.col("zone_id").alias("pu_zone"), "borough"), "pu_zone", "left")

    (test.filter("hotspot_actual OR hotspot_pred")
         .select("service", "pu_zone", "borough", "pickup_hour", "pickups", "gbt", "ref_mean", "ref_std",
                 "hotspot_actual", "hotspot_pred")
         .write.mode("overwrite").parquet(f"{a.out}/gold/hotspots"))
    hs = test.groupBy("service").agg(
        F.sum(F.col("hotspot_actual").cast("int")).alias("actual"),
        F.sum(F.col("hotspot_pred").cast("int")).alias("predicted"),
        F.sum((F.col("hotspot_actual") & F.col("hotspot_pred")).cast("int")).alias("both"))
    hot = [dict(r.asDict(), precision=(r.both / r.predicted if r.predicted else None),
                recall=(r.both / r.actual if r.actual else None)) for r in hs.collect()]

    imp = {}
    for name in ("gbt", "gbt_noweather"):
        feats = specs[name][1]
        v = models[name].stages[-1].featureImportances
        imp[name] = sorted(({"feature": f, "importance": round(float(v[i]), 4)} for i, f in enumerate(feats)),
                           key=lambda d: -d["importance"])

    report = dict(
        version=a.version, split=dict(train_end=a.train_end, valid_end=a.valid_end, test_end=a.test_end),
        rows=counts, train_frac=a.train_frac, has_weather=has_weather, fit_sec=fit_sec,
        gbt_params=dict(maxIter=a.gbt_iter, maxDepth=a.gbt_depth),
        valid_overall=metrics(out.filter(F.col("split") == "valid"), preds, ["service"]),
        test_overall=metrics(test, preds, ["service"]),
        test_by_borough=metrics(test, ["gbt", "lag_1h"], ["service", "borough"]),
        test_by_hour=metrics(test, ["gbt", "gbt_noweather", "lag_1h"], ["service", "hour_of_day"]),
        test_holiday=metrics(test, ["gbt", "gbt_noweather", "lag_1h", "lag_168h"], ["service", "is_holiday"]),
        test_rain=metrics(test, ["gbt", "gbt_noweather", "lag_1h"], ["service", "is_rain"]),
        hotspots=hot, feature_importance=imp, runtime_sec=round(time.time() - t0, 1))
    spark.createDataFrame([(json.dumps(report, default=str),)], ["json"]) \
         .coalesce(1).write.mode("overwrite").text(f"{a.out}/summaries/model_metrics")
    print("MODEL_REPORT " + json.dumps(report, default=str, indent=1))
    spark.stop()


if __name__ == "__main__":
    main()
