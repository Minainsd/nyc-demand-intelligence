"""
NYC Urban Mobility Demand Intelligence — dashboard (serving layer = MongoDB Atlas).

Reads only from Atlas (live_forecasts, live_status, zones + Atlas Search, zone_daily,
forecasts_daily, hotspots) plus small static results shipped in app/static/ (model metrics,
benchmark, query results computed on Dataproc).

Run locally:   .venv/bin/streamlit run app/streamlit_app.py
Config:        MDB_URI / MDB_DB from the environment or Final Project/.env (never committed).
"""
import json
import os
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
try:
    from dotenv import load_dotenv
    load_dotenv(HERE.parent / ".env")
except ImportError:
    pass

SERVICE_LABEL = {"fhvhv": "HVFHV (Uber/Lyft)", "yellow": "Yellow taxi"}
COLOR = {"fhvhv": "#2a78d6", "yellow": "#eb6834"}
ACTUAL, MUTED = "#22a06b", "#8a96a3"   # actual = green: visible on light and dark themes

st.set_page_config(page_title="NYC demand intelligence", layout="wide")


@st.cache_resource
def db():
    uri = os.environ.get("MDB_URI", "").strip().strip('"').strip("'")
    if not uri:
        st.error("MDB_URI is not set (Final Project/.env locally, Secret Manager on Cloud Run).")
        st.stop()
    return MongoClient(uri, serverSelectionTimeoutMS=15000)[os.environ.get("MDB_DB", "nyc_demand")]


@st.cache_data(ttl=20)
def live():
    d = db()
    status = d.live_status.find_one({"_id": "latest"}, {"_id": 0})
    rows = list(d.live_forecasts.find({}, {"_id": 0}))
    return status, pd.DataFrame(rows)


@st.cache_data(ttl=3600)
def search_zones(text):
    if len(text) < 2:
        return []
    pipe = [{"$search": {"index": "zone_search", "autocomplete": {"query": text, "path": "zone_name",
                                                                   "fuzzy": {"maxEdits": 1}}}},
            {"$limit": 8}, {"$project": {"_id": 0, "zone_id": 1, "zone_name": 1, "borough": 1}}]
    return list(db().zones.aggregate(pipe))


@st.cache_data(ttl=3600)
def zone_daily(zone_id, service):
    rows = db().zone_daily.find({"zone_id": zone_id, "service": service}, {"_id": 0, "date": 1, "total": 1})
    df = pd.DataFrame(rows)
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date") if not df.empty else df


@st.cache_data(ttl=3600)
def forecast_day(zone_id, service, date):
    doc = db().forecasts_daily.find_one({"zone_id": zone_id, "service": service, "date": date}, {"_id": 0})
    prev = db().forecasts_daily.find_one({"zone_id": zone_id, "service": service,
                                          "date": str((pd.Timestamp(date) - pd.Timedelta(days=1)).date())},
                                         {"_id": 0, "actual": 1})
    return doc, prev


@st.cache_data(ttl=3600)
def hotspot_ranking(service):
    pipe = [{"$match": {"service": service}},
            {"$group": {"_id": {"zone": "$zone_name", "borough": "$borough"},
                        "actual": {"$sum": {"$cond": ["$hotspot_actual", 1, 0]}},
                        "predicted": {"$sum": {"$cond": ["$hotspot_pred", 1, 0]}},
                        "caught": {"$sum": {"$cond": [{"$and": ["$hotspot_actual", "$hotspot_pred"]}, 1, 0]}}}},
            {"$sort": {"actual": -1}}, {"$limit": 15}]
    rows = [{"zone": r["_id"]["zone"], "borough": r["_id"]["borough"], **{k: r[k] for k in ("actual", "predicted", "caught")}}
            for r in db().hotspots.aggregate(pipe)]
    return pd.DataFrame(rows)


@st.cache_data(ttl=3600)
def hotspot_totals():
    pipe = [{"$group": {"_id": "$service",
                        "actual": {"$sum": {"$cond": ["$hotspot_actual", 1, 0]}},
                        "predicted": {"$sum": {"$cond": ["$hotspot_pred", 1, 0]}},
                        "caught": {"$sum": {"$cond": [{"$and": ["$hotspot_actual", "$hotspot_pred"]}, 1, 0]}}}}]
    return {r["_id"]: r for r in db().hotspots.aggregate(pipe)}


def static_json(name):
    return json.loads((STATIC / name).read_text())


def static_csv(name):
    return pd.read_csv(STATIC / name)


# ---------------------------------------------------------------- header
st.title("NYC Urban Mobility Demand Intelligence")
st.caption("Next-hour pickup forecasts for 263 NYC taxi zones · yellow taxi + HVFHV · "
           "Spark on Dataproc → MongoDB Atlas → this app")
service = st.radio("Service", ["fhvhv", "yellow"], format_func=SERVICE_LABEL.get, horizontal=True)
tab_live, tab_zone, tab_hot, tab_model = st.tabs(["Live forecast", "Zone explorer", "Hotspots", "Model & scale"])

# ---------------------------------------------------------------- live
with tab_live:
    status, lf = live()
    if not status or lf.empty:
        st.info("No live forecasts yet. Start the streaming job: ./scripts/dataproc.sh stream")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Newest complete hour", status["newest_complete_hour"][:16])
        c2.metric("Forecast for", status["target_hour"].replace("T", " ")[:16])
        c3.metric("Predicted hotspots (both services)", status["hotspots"])
        st.caption("Trips are replayed from TLC records (TLC publishes monthly), streamed through Spark "
                   "Structured Streaming; each completed hour triggers a GBT forecast for the next hour.")
        cur = lf[(lf["service"] == service) & (lf["target_hour"] == lf["target_hour"].max())]
        top = cur.sort_values("forecast", ascending=False).head(15)
        bars = alt.Chart(top).mark_bar(color=COLOR[service], cornerRadiusEnd=4).encode(
            x=alt.X("forecast:Q", title="Forecast pickups, next hour"),
            y=alt.Y("zone_name:N", sort="-x", title=None, axis=alt.Axis(labelLimit=260)),
            tooltip=["zone_name", "borough", "forecast", "lag_1h", "expected", "hotspot_pred"])
        st.altair_chart(bars.properties(height=420, title="Busiest zones in the next hour"), width="stretch")
        hs = cur[cur["hotspot_pred"]].sort_values("forecast", ascending=False)
        st.subheader(f"Predicted hotspots ({len(hs)})")
        st.caption("Hotspot = forecast above the zone's same-hour mean of the previous 8 weeks + 2σ, and ≥ 10 pickups.")
        st.dataframe(hs[["zone_name", "borough", "forecast", "expected", "lag_1h"]].rename(
            columns={"expected": "usual (8-wk mean)", "lag_1h": "last hour"}), hide_index=True, width="stretch")

# ---------------------------------------------------------------- zone explorer
with tab_zone:
    q = st.text_input("Search a zone (Atlas Search autocomplete)", value="Times Sq")
    hits = search_zones(q)
    if not hits:
        st.info("Type at least 2 letters of a zone name.")
    else:
        pick = st.selectbox("Zone", hits, format_func=lambda h: f"{h['zone_name']} · {h['borough']} (#{h['zone_id']})")
        zd = zone_daily(pick["zone_id"], service)
        if not zd.empty:
            line = alt.Chart(zd).mark_line(color=COLOR[service], strokeWidth=2).encode(
                x=alt.X("date:T", title=None), y=alt.Y("total:Q", title="Pickups per day"),
                tooltip=[alt.Tooltip("date:T"), "total"])
            st.altair_chart(line.properties(height=260, title=f"Daily pickups in 2025 — {SERVICE_LABEL[service]}"),
                            width="stretch")
        day = st.date_input("Day (forecasts held for Oct–Dec 2025)", value=pd.Timestamp("2025-12-12"),
                            min_value=pd.Timestamp("2025-10-01"), max_value=pd.Timestamp("2025-12-31"))
        doc, prev = forecast_day(pick["zone_id"], service, str(day))
        if doc:
            last = [prev["actual"][23] if prev else None] + doc["actual"][:23]     # last-hour baseline
            df = pd.DataFrame({"hour": range(24), "Actual": doc["actual"], "GBT forecast": doc["gbt"],
                               "Last hour (baseline)": last}).melt("hour", var_name="series", value_name="pickups")
            ch = alt.Chart(df).mark_line(point=alt.OverlayMarkDef(size=30)).encode(
                x=alt.X("hour:O", title="Hour of day"), y=alt.Y("pickups:Q", title="Pickups"),
                color=alt.Color("series:N", scale=alt.Scale(
                    domain=["Actual", "GBT forecast", "Last hour (baseline)"], range=[ACTUAL, COLOR[service], MUTED]),
                    legend=alt.Legend(orient="top", title=None)),
                strokeDash=alt.condition(alt.datum.series == "Last hour (baseline)", alt.value([4, 3]), alt.value([1, 0])),
                tooltip=["hour", "series", "pickups"])
            st.altair_chart(ch.properties(height=300, title=f"Hourly: actual vs forecast, {day}"), width="stretch")
            m1, m2 = st.columns(2)
            m1.metric("MAE, GBT (this zone-day)", doc["mae_gbt"])
            m2.metric("MAE, last hour", doc["mae_last_hour"])

# ---------------------------------------------------------------- hotspots
with tab_hot:
    tot = hotspot_totals().get(service)
    if tot:
        c1, c2, c3 = st.columns(3)
        c1.metric("Actual hotspot zone-hours (Q4 2025)", f"{tot['actual']:,}")
        c2.metric("Precision of predicted hotspots", f"{tot['caught'] / max(tot['predicted'], 1):.0%}")
        c3.metric("Recall (share caught a step ahead)", f"{tot['caught'] / max(tot['actual'], 1):.0%}")
    hr = hotspot_ranking(service)
    if not hr.empty:
        long = hr.melt(["zone", "borough"], ["actual", "caught"], var_name="kind", value_name="hours")
        long["kind"] = long["kind"].map({"actual": "Hotspot hours", "caught": "Caught by model"})
        ch = alt.Chart(long).mark_bar(cornerRadiusEnd=4).encode(
            x=alt.X("hours:Q", title="Zone-hours, Oct–Dec 2025"),
            y=alt.Y("zone:N", title=None, axis=alt.Axis(labelLimit=260),
                    sort=alt.EncodingSortField("hours", op="max", order="descending")),
            color=alt.Color("kind:N", scale=alt.Scale(domain=["Hotspot hours", "Caught by model"],
                                                      range=[MUTED, COLOR[service]]),
                            legend=alt.Legend(orient="top", title=None)),
            yOffset="kind:N", tooltip=["zone", "borough", "kind", "hours"])
        st.altair_chart(ch.properties(height=520, title="Zones most often in hotspot state"), width="stretch")
        st.caption("Computed live in MongoDB with an aggregation pipeline ($group over the hotspots collection).")

# ---------------------------------------------------------------- model & scale
with tab_model:
    rep = static_json("model_report.json")
    names = {"gbt": "GBT (with weather)", "gbt_noweather": "GBT (no weather)", "linreg": "Linear regression",
             "lag_1h": "Last hour", "lag_24h": "Same hour yesterday", "lag_168h": "Same hour last week",
             "same_hour_mean_4w": "4-week same-hour mean"}
    t = next(r for r in rep["test_overall"] if r["service"] == service)
    mae = pd.DataFrame([{"model": names[k], "MAE": round(t[f"mae_{k}"], 2),
                         "kind": "MLlib model" if k in ("gbt", "gbt_noweather", "linreg") else "Naive baseline"}
                        for k in names])
    ch = alt.Chart(mae).mark_bar(cornerRadiusEnd=4).encode(
        x=alt.X("MAE:Q", title=f"MAE, pickups per zone-hour (mean {t['mean_actual']:.1f})"),
        y=alt.Y("model:N", sort="x", title=None, axis=alt.Axis(labelLimit=260, labelOverlap=False)),
        color=alt.Color("kind:N", scale=alt.Scale(range=[COLOR[service], MUTED]), legend=alt.Legend(orient="top", title=None)),
        tooltip=["model", "MAE"])
    st.altair_chart(ch.properties(height=340, title="Test set = all of 2025 (trained on 2023-01 … 2024-09)"),
                    width="stretch")
    q3 = static_csv("q3_model_vs_baseline_by_hour.csv")
    q3 = q3[q3["service"] == service]
    gain = alt.Chart(q3).mark_line(color=COLOR[service], strokeWidth=2, point=True).encode(
        x=alt.X("hour_of_day:O", title="Hour of day"), y=alt.Y("gain_pct:Q", title="MAE reduction vs last hour (%)"),
        tooltip=["hour_of_day", "gain_pct", "mae_gbt", "mae_last_hour"])
    st.markdown("**Where the model helps most** — MAE reduction vs *last hour*, by hour of day (2025)")
    st.altair_chart(gain.properties(height=240), width="stretch")

    st.subheader("Scale: one machine vs a cluster (same Spark job, Dataproc)")
    b = static_json("benchmark.json")
    st.dataframe(pd.DataFrame(b["rows"]).rename(columns={"data": "input", "single_node": "single node",
                                                         "cluster_3w": "1 master + 3 workers"}),
                 hide_index=True, width="stretch")
    st.caption(b["note"] + f" 3-year run: shuffle {b['three_year_metrics']['shuffle_gb']} GB, "
               f"disk spill {b['three_year_metrics']['disk_spill_gb']} GB.")
