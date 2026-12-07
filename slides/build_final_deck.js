// Final presentation deck, redesigned for a 10-minute talk (11 slides).
// Story: problem -> data -> EDA -> architecture -> scale & checks -> model -> results -> market -> conclusions.
// Every number is read from the project outputs (model report, run report, query results, benchmark)
// or copied from the printed outputs of notebooks/eda_duckdb.ipynb (marked "EDA notebook").
// Run: PPTX_SKILL=<pptx skill dir> NODE_PATH=<dir with pptxgenjs> node build_final_deck.js
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const ROOT = path.join(__dirname, "..");
const OUT = path.join(__dirname, "Final_NYC_Demand_ZifeiQu.pptx");
const J = (p) => JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8"));
const CSV = (p) => {
  const [h, ...rows] = fs.readFileSync(path.join(ROOT, p), "utf8").trim().split("\n");
  const keys = h.split(",");
  return rows.map((r) => Object.fromEntries(r.split(",").map((v, i) => [keys[i], isNaN(+v) ? v : +v])));
};
const M = J("data/out/dataproc/model_report.json");
const RUN = J("data/out/dataproc/run_report_3yr_v2.json");
const BENCH = J("app/static/benchmark.json");
const Q1 = CSV("queries/results/q1_congestion_pricing.csv");
const Q2 = CSV("queries/results/q2_rain_effect.csv");
const Q3 = CSV("queries/results/q3_model_vs_baseline_by_hour.csv");
const Q4 = CSV("queries/results/q4_hotspot_ranking.csv");
const Q6 = CSV("queries/results/q6_holiday_effect.csv");
const Q7 = CSV("queries/results/q7_market_share.csv");
const T = Object.fromEntries(M.test_overall.map((r) => [r.service, r]));
const HOT = Object.fromEntries(M.hotspots.map((r) => [r.service, r]));
const HOL = Object.fromEntries(M.test_holiday.filter((r) => r.is_holiday).map((r) => [r.service, r]));
const fmt = (n) => Math.round(n).toLocaleString("en-US");
const pct = (x) => (100 * x).toFixed(0) + "%";
const lower = (a, b) => (100 * (1 - a / b)).toFixed(0);
const ASSET = (f) => path.join(__dirname, "assets", f);
const DASH_URL = "nyc-demand-dashboard-875391735355.us-east1.run.app";
const REPO_URL = "github.com/Minainsd/nyc-demand-intelligence";

const gainBest = { fhvhv: lower(T.fhvhv.mae_gbt, T.fhvhv.mae_same_hour_mean_4w), yellow: lower(T.yellow.mae_gbt, T.yellow.mae_same_hour_mean_4w) };
const gainLast = { fhvhv: lower(T.fhvhv.mae_gbt, T.fhvhv.mae_lag_1h), yellow: lower(T.yellow.mae_gbt, T.yellow.mae_lag_1h) };
const rawM = (RUN.counts.raw_rows / 1e6).toFixed(1);
const cleanM = (RUN.counts.clean_rows / 1e6).toFixed(1);
const keptPct = (100 * RUN.counts.clean_rows / RUN.counts.raw_rows).toFixed(2);

// ---------- design system ----------
const THEME = {
  name: "NYC Demand",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "14202B", lt1: "FFFFFF", dk2: "1C3144", lt2: "F3F4F6",
    accent1: "2A78D6", accent2: "EB6834", accent3: "0F7A45", accent4: "5F6B76",
    accent5: "D9DEE3", accent6: "8A94A0", hlink: "2A78D6", folHlink: "6250D6",
  },
};
const HX = { ink: "14202B", navy: "1C3144", grey: "5F6B76", mute: "8A94A0", rule: "D9DEE3", blue: "2A78D6",
  orange: "EB6834", red: "B3261E", lt: "F3F4F6", paleNavy: "AFC3D6" };
const L = 0.7, W = 11.93;           // left margin and content width (13.333 - 2 x 0.7)

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";        // 13.333 x 7.5 in
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "NYC Urban Mobility Demand Intelligence";
pres.author = "Zifei Qu";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: L, y: 1.75, w: W, h: 1.5, fontSize: 40,
        color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "kicker", type: "body", x: L, y: 0.42, w: 8, h: 0.3, fontSize: 12, bold: true,
        color: C.accent1, margin: 0, valign: "top" }, text: "" } },
    { placeholder: { options: { name: "title", type: "title", x: L, y: 0.72, w: W, h: 0.75, fontSize: 28,
        color: C.text2, valign: "top", align: "left", margin: 0 }, text: "" } },
    { line: { x: L, y: 6.98, w: W, h: 0, line: { color: C.accent5, width: 0.75 } } },
    { text: { text: "NYC Urban Mobility Demand Intelligence  ·  Zifei Qu  ·  ADSP 32030", options: { x: L, y: 7.05,
        w: 8, h: 0.28, fontSize: 10, color: C.accent6, margin: 0 } } },
  ],
  slideNumber: { x: 12.13, y: 7.05, w: 0.5, h: 0.28, fontSize: 10, color: C.accent6, align: "right", margin: 0 },
});

function content(section, kicker, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(kicker, { placeholder: "kicker" });
  s.addText(title, { placeholder: "title" });
  return s;
}
const T_ = (s, text, o) => s.addText(text, { margin: 0, valign: "top", isTextBox: true, fontSize: 15, color: HX.ink, ...o });
function rule(s, x, y, w, color = HX.rule) {
  s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color, width: 0.75 }, objectName: "rule" });
}
// small uppercase section label with a hairline above it: the deck's one recurring motif
function label(s, x, y, w, text, color = HX.grey) {
  rule(s, x, y - 0.1, w);
  T_(s, text.toUpperCase(), { x, y, w, h: 0.28, fontSize: 11.5, bold: true, color, charSpacing: 1 });
}
function stat(s, x, y, w, big, caption, o = {}) {
  T_(s, big, { x, y, w, h: 0.6, fontSize: o.size || 30, fontFace: THEME.headFontFace, color: o.color || HX.navy,
    valign: "bottom" });
  T_(s, caption, { x, y: y + 0.66, w, h: o.capH || 0.75, fontSize: o.capSize || 13, color: o.capColor || HX.grey });
}
const source = (s, text, y = 6.6) => T_(s, text, { x: L, y, w: W, h: 0.3, fontSize: 10.5, color: HX.mute, italic: true });
function box(s, x, y, w, h, head, sub, kind) {
  const dark = kind === "compute";
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: dark ? HX.navy : kind === "serve" ? "E8F0FA" : "FFFFFF" },
    line: { color: dark ? HX.navy : kind === "serve" ? HX.blue : "B8C1CA", width: 1 }, objectName: "box " + head });
  s.addText([{ text: head, options: { bold: true, fontSize: 13, color: dark ? "FFFFFF" : HX.ink, breakLine: true } },
             { text: sub, options: { fontSize: 10.5, color: dark ? "D9DEE3" : HX.grey } }],
    { x: x + 0.08, y, w: w - 0.16, h, align: "center", valign: "middle", margin: 0, isTextBox: true });
}
function arrow(s, x1, y1, x2, y2) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1, line: { color: "7D8893", width: 1.25, endArrowType: "triangle" }, objectName: "arrow" });
}
const chartText = { catAxisLabelColor: HX.grey, valAxisLabelColor: HX.grey, catAxisLabelFontFace: "+mn-lt",
  valAxisLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt", catAxisLabelFontSize: 12,
  valAxisLabelFontSize: 12, legendFontSize: 12, legendColor: HX.ink, titleColor: HX.ink, titleFontSize: 13,
  valGridLine: { color: "E6E9EC", size: 0.75 }, catGridLine: { style: "none" }, catAxisLineShow: true,
  valAxisLineShow: false, catAxisLineColor: HX.rule, dataLabelFontFace: "+mn-lt", dataLabelColor: HX.grey };
const SVC = { fhvhv: "HVFHV (Uber/Lyft)", yellow: "Yellow taxi" };
const noBorder = { type: "none" };
const hair = { type: "solid", pt: 0.75, color: HX.rule };
const cellB = [noBorder, noBorder, hair, noBorder];   // bottom hairline only

// ============ 1. Title ============
pres.addSection({ title: "Problem" });
let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Problem" });
T_(s, "ADSP 32030 SCALABLE DATA SYSTEMS  ·  FINAL PROJECT", { x: L, y: 0.75, w: W, h: 0.3, fontSize: 12, bold: true,
  color: HX.paleNavy, charSpacing: 1 });
s.addText("NYC Urban Mobility Demand Intelligence", { placeholder: "title" });
T_(s, "Forecasting next-hour taxi and ride-hail pickups in all 263 NYC taxi zones, and flagging demand hotspots",
  { x: L, y: 3.4, w: 10.5, h: 0.9, fontSize: 20, color: "D9DEE3" });
[[rawM + "M", "trips, 2023–2025, processed with Spark on Dataproc"],
 [gainBest.fhvhv + "–" + gainBest.yellow + "%", "lower forecast error than the best simple rule"],
 ["4 tools", "Spark · MongoDB Atlas · Cloud Run · DuckDB"]].forEach(([big, cap], i) => {
  const x = L + i * 4.0;
  if (i) s.addShape(pres.shapes.LINE, { x: x - 0.3, y: 5.0, w: 0, h: 1.1, line: { color: "3E5468", width: 0.75 } });
  stat(s, x, 4.85, 3.5, big, cap, { color: "FFFFFF", capColor: HX.paleNavy, size: 32, capSize: 13.5 });
});
T_(s, "Zifei Qu  ·  December 2026", { x: L, y: 6.75, w: 6, h: 0.3, fontSize: 13, color: HX.paleNavy });
s.addNotes("Hi, I'm Zifei. My project forecasts next-hour taxi and ride-hail pickups for every NYC taxi zone and flags zones that are about to get unusually busy. It processes 844 million trips with Spark, and its forecasts have 15 to 16 percent lower error than the best simple rule.");

// ============ 2. Problem ============
s = content("Problem", "01  PROBLEM", "Where will riders need a car in the next hour?");
label(s, L, 1.85, 5.9, "The question");
T_(s, "Can three years of trip records forecast next-hour pickups for each taxi zone, and flag zones that are about to get unusually busy?",
  { x: L, y: 2.2, w: 5.9, h: 1.9, fontSize: 22, fontFace: THEME.headFontFace, color: HX.navy });
label(s, L, 4.5, 5.9, "Who uses the answer");
T_(s, [
  { text: "Fleet operators ", options: { bold: true } },
  { text: "decide where to send idle cars before demand shows up.", options: { breakLine: true } },
  { text: "City planners (TLC, DOT) ", options: { bold: true } },
  { text: "decide where curb space and enforcement are needed." },
], { x: L, y: 4.85, w: 5.9, h: 1.5, paraSpaceAfter: 10 });
label(s, 7.2, 1.85, 5.43, "Success means");
[["1", "Beat the rules operators already use (last hour, last week, 4-week average) on a year the model never saw.", 2.2],
 ["2", "Flag zones that will be unusually busy in the next hour.", 3.2]].forEach(([num, t, y]) => {
  T_(s, num, { x: 7.2, y: y - 0.04, w: 0.35, h: 0.4, fontSize: 20, fontFace: THEME.headFontFace, color: HX.blue });
  T_(s, t, { x: 7.6, y, w: 5.03, h: 0.9 });
});
label(s, 7.2, 4.5, 5.43, "Why it needs a cluster");
stat(s, 7.2, 4.75, 2.5, "280M", "trips a year, in two feeds with different schemas");
stat(s, 10.0, 4.75, 2.63, "13.8M", "zone-hour rows: 2 services × 263 zones × 26,304 hours");
s.addNotes("The question is whether historical trip records can forecast next-hour pickups by zone and flag emerging hotspots. The users are fleet operators, who decide where to send idle cars, and city planners, who manage curb space. Success means beating the simple rules people already use, on a year the model never saw. And it is a big-data problem: about 280 million trips a year and 13.8 million zone-hour rows.");

// ============ 3. Data sources ============
pres.addSection({ title: "Data" });
s = content("Data", "02  DATA", "Three public sources, joined on the hour");
[["NYC TLC trip records", rawM + "M", "trips, Jan 2023 – Dec 2025",
  ["Yellow taxi and HVFHV (Uber, Lyft)", "72 monthly Parquet files, 19.7 GB", "Pickup time and zone, distance, fare"]],
 ["Hourly weather", fmt(RUN.counts.hours), "hours, no gaps",
  ["Open-Meteo historical archive (ERA5)", "Central Park: temperature, rain, snow, wind", "Same wall-clock hours as the trips"]],
 ["US federal holidays", String(RUN.counts.holiday_hours), "holiday hours",
  ["Computed by rule (5 U.S.C. 6103)", "Observed weekday included", "Day-before and day-after flags"]]].forEach(([head, big, cap, lines], i) => {
  const x = L + i * 4.07;
  label(s, x, 1.85, 3.75, head);
  stat(s, x, 2.15, 3.75, big, cap, { size: 32, capH: 0.35 });
  T_(s, lines.map((t, j) => ({ text: t, options: { breakLine: j < lines.length - 1 } })),
    { x, y: 3.3, w: 3.75, h: 1.3, fontSize: 14, paraSpaceAfter: 5 });
});
label(s, L, 5.05, W, "From trips to the modelling table");
[[rawM + "M", "raw trips"], [cleanM + "M", `clean trips (${keptPct}% kept)`], [fmt(RUN.counts.zone_hour_rows), "zone-hour rows, zero-filled"],
 ["Model, queries, app", "all read the same gold table"]].forEach(([big, cap], i) => {
  const x = L + i * 3.05;
  T_(s, [{ text: big, options: { bold: true, fontSize: 18, color: HX.navy, breakLine: true } },
         { text: cap, options: { fontSize: 12.5, color: HX.grey } }], { x, y: 5.35, w: 2.6, h: 0.8 });
  if (i < 3) T_(s, "→", { x: x + 2.6, y: 5.33, w: 0.4, h: 0.4, fontSize: 20, color: HX.mute, align: "center" });
});
source(s, "Sources: NYC Taxi & Limousine Commission trip record data; weather data by Open-Meteo.com (CC BY 4.0), based on Copernicus ERA5.");
s.addNotes("Three sources. TLC trip records for yellow taxis and Uber/Lyft, 2023 to 2025: 72 files, about 20 GB. Hourly weather from Open-Meteo, with no gaps. And US federal holidays, computed by rule. After cleaning we keep 99.9 percent of trips, and everything is aggregated to one table with one row per service, zone and hour: 13.8 million rows.");

// ============ 4. EDA: raw quality ============
pres.addSection({ title: "EDA" });
s = content("EDA", "03  EXPLORATORY ANALYSIS", "The raw data is complete where we need it, and messy elsewhere");
s.addImage({ path: ASSET("eda2_missing_values_notitle.png"), x: L, y: 1.7, w: W, h: W * 689 / 2568,
  altText: "Share of 2023-2025 rows that are null: five yellow columns at 13.3%, HVFHV originating_base_num 26.9% and on_scene_datetime 19.0%" });
// numbers from the EDA notebook's printed outputs
// shape, missing values, outliers, schema drift, the surprise
[[fmt(RUN.counts.raw_rows), "rows; DuckDB's footer count matches Spark's exactly"],
 ["0 nulls", "in the six columns the pipeline uses; passenger_count 2% → 28% missing"],
 ["312,722 mi", "longest trip; also a $325,478 fare and negative durations. Each has a reject rule"],
 ["4 changes", "to the schema between files: integer widths, airport_fee spelling, a new 2025 fee"],
 ["100%", "of Helix trips (new 2025 vendor) have dropoff time = pickup time"]].forEach(([big, cap], i) => {
  const x = L + i * 2.42;
  stat(s, x, 4.95, 2.22, big, cap, { size: 21, capSize: 12, capH: 0.95 });
});
source(s, "Local DuckDB on all 72 raw files (footer statistics plus column scans) and 3 sample months  ·  notebooks/eda_duckdb.ipynb");
s.addNotes("Before building anything, I profiled the raw data with DuckDB on my laptop. DuckDB reads Parquet footers over HTTPS, so all 72 files could be checked without downloading them. Its row count matches Spark exactly. The columns the pipeline uses have no nulls; the nulls are in columns I don't use, and passenger count gets worse every year, so I model trip counts, not passengers. Outliers are rare but extreme, almost all in yellow: a 312,722-mile trip, a $325,478 fare, negative durations. Each gets an explicit reject rule, and every reject is counted. The schema also drifts between months, so every file is cast to one schema. And a new 2025 vendor writes the dropoff time equal to the pickup time on every trip.");

// ============ 5. EDA -> design ============
s = content("EDA", "03  EXPLORATORY ANALYSIS", "Demand is sparse, concentrated and weekly, and the design follows");
s.addImage({ path: ASSET("eda7_weekly_rhythm_notitle.png"), x: L, y: 1.62, w: W, h: W * 617 / 2554,
  altText: "Mean pickups per zone-hour by weekday and hour: weekday commute peaks, busy late Friday and Saturday nights" });
[["Sparse", "52%", "of yellow zone-hours have zero pickups (HVFHV: 4%)", "Zero-fill the zone × hour grid; a hotspot needs ≥ 10 pickups"],
 ["Concentrated", "15 zones", "carry half of all yellow pickups (HVFHV: 57)", "Set hotspot thresholds per zone and hour, never city-wide"],
 ["Weekly", "168 h", "the pattern repeats every week, as the heatmap shows", "Features: last hour, yesterday, same hour last week, 4-week mean"]].forEach(([lab, big, cap, design], i) => {
  const x = L + i * 4.07;
  label(s, x, 4.75, 3.75, lab);
  T_(s, [{ text: big + "  ", options: { fontSize: 22, fontFace: THEME.headFontFace, color: HX.navy } },
         { text: cap, options: { fontSize: 12.5, color: HX.grey } }], { x, y: 5.05, w: 3.75, h: 0.75 });
  T_(s, [{ text: "Design  ", options: { bold: true, color: HX.blue } }, { text: design }],
    { x, y: 5.85, w: 3.75, h: 0.7, fontSize: 13 });
});
s.addNotes("Three facts about demand shaped the model. It is sparse: half of yellow zone-hours have zero pickups, so the table is zero-filled and a hotspot needs at least 10 pickups. It is concentrated: 15 zones carry half of all yellow pickups, so hotspot thresholds are set per zone. And it is weekly, as the heatmap shows, so the key features are last hour, yesterday and the same hour last week.");

// ============ 6. Architecture ============
pres.addSection({ title: "Architecture" });
s = content("Architecture", "04  ARCHITECTURE", "One batch path and one live path, served from MongoDB Atlas");
const cx = (i) => L + i * 2.056, bw = 1.65, R1 = 2.3, R2 = 4.05;
T_(s, "BATCH", { x: cx(0), y: R1 - 0.32, w: 2, h: 0.25, fontSize: 10.5, bold: true, color: HX.mute, charSpacing: 1 });
T_(s, "LIVE (REPLAYED FEED)", { x: cx(0), y: R2 - 0.32, w: 3, h: 0.25, fontSize: 10.5, bold: true, color: HX.mute, charSpacing: 1 });
box(s, cx(2), 1.58, bw, 0.5, "US holidays", "rule-based, in Spark");
box(s, cx(0), R1, bw, 0.52, "TLC trips", "monthly Parquet");
box(s, cx(0), R1 + 0.6, bw, 0.52, "Open-Meteo", "hourly weather");
box(s, cx(1), R1, bw, 1.12, "GCS raw/", "byte-for-byte copies");
box(s, cx(2), R1, bw, 1.12, "Dataproc · Spark", "clean · aggregate · MLlib GBT · SQL", "compute");
box(s, cx(3), R1, bw, 1.12, "GCS silver · gold", "trips, zone-hours, forecasts");
box(s, cx(4), R1, bw, R2 + 1.1 - R1, "MongoDB Atlas", "zone-days · forecasts · hotspots · live forecasts · Atlas Search", "serve");
box(s, cx(5), R1, bw, R2 + 1.1 - R1, "Cloud Run", "Streamlit dashboard, public URL", "serve");
box(s, cx(1), R2, bw, 1.1, "Trip replay", "hour by hour from raw/");
box(s, cx(2), R2, bw, 1.1, "Structured Streaming", "hourly counts → next-hour forecast", "compute");
arrow(s, cx(0) + bw, R1 + 0.26, cx(1), R1 + 0.26);
arrow(s, cx(0) + bw, R1 + 0.86, cx(1), R1 + 0.86);
arrow(s, cx(2) + bw / 2, 2.08, cx(2) + bw / 2, R1);
arrow(s, cx(1) + bw, R1 + 0.56, cx(2), R1 + 0.56);
arrow(s, cx(2) + bw, R1 + 0.56, cx(3), R1 + 0.56);
arrow(s, cx(3) + bw, R1 + 0.56, cx(4), R1 + 0.56);
arrow(s, cx(4) + bw, (R1 + R2 + 1.1) / 2, cx(5), (R1 + R2 + 1.1) / 2);
arrow(s, cx(1) + bw / 2, R1 + 1.12, cx(1) + bw / 2, R2);
arrow(s, cx(1) + bw, R2 + 0.55, cx(2), R2 + 0.55);
arrow(s, cx(3) + 0.5, R1 + 1.12, cx(2) + bw, R2 + 0.3);
arrow(s, cx(2) + bw, R2 + 0.8, cx(4), R2 + 0.8);
T_(s, "model + history", { x: cx(3) + 0.25, y: R2 - 0.2, w: 1.5, h: 0.25, fontSize: 10.5, color: HX.grey, italic: true });
label(s, L, 5.5, W, "Why each tool");
[["Spark on Dataproc", "844M trips do not fit one machine; the work is spread over 3 workers."],
 ["MongoDB Atlas", "The dashboard reads one zone-day document per request; Atlas Search finds zones by name."],
 ["Cloud Run", "A container with a public URL that scales to zero; the database secret stays in Secret Manager."],
 ["DuckDB (local)", "SQL straight on Parquet from a laptop, for EDA and an independent second count."]].forEach(([h, b], i) => {
  T_(s, [{ text: h, options: { bold: true, breakLine: true } }, { text: b, options: { color: HX.grey } }],
    { x: L + i * 3.03, y: 5.8, w: 2.8, h: 1.0, fontSize: 12.5 });
});
s.addNotes("Data lands byte-for-byte in Cloud Storage. Spark on Dataproc cleans it, aggregates it, trains the model and runs the SQL queries, writing silver and gold tables back to storage. Results go to MongoDB Atlas, which serves the dashboard on Cloud Run. The live path replays trips hour by hour into Spark Structured Streaming, which writes a next-hour forecast to Atlas. Each tool has one job: Spark for scale, Atlas for serving and search, Cloud Run for the public app, and DuckDB on my laptop for EDA and a second count.");

// ============ 7. Scale & checks ============
pres.addSection({ title: "Scale & checks" });
s = content("Scale & checks", "05  SCALE AND CORRECTNESS", "One machine fails; the cluster finishes. Every count is checked.");
const th = (t, a = "left") => ({ text: t, options: { bold: true, fontSize: 12.5, color: HX.grey, align: a, border: cellB } });
const td = (t, o = {}) => ({ text: t, options: { fontSize: 14, color: HX.ink, border: cellB, ...o } });
label(s, L, 1.85, 6.2, "Same Spark job, two setups");
s.addTable([[th("Input"), th("1 machine, 16 GB"), th("3-worker cluster")],
  ...BENCH.rows.map((r) => {
    const cl = /844M/.test(r.data) ? fmt(RUN.counts.runtime_sec) + " s" : r.cluster_3w;
    return [td(r.data), td(r.single_node.replace(" (out of memory)", ", out of memory"), /killed/.test(r.single_node) ? { color: HX.red } : {}),
            td(cl, cl !== "–" ? { bold: true } : {})];
  })], { x: L, y: 2.15, w: 6.2, colW: [2.6, 2.1, 1.5], rowH: 0.42, margin: [0.04, 0.05, 0.04, 0], valign: "middle" });
label(s, L, 5.0, 6.2, "What crosses the shuffle");
T_(s, `Key (service, zone, hour). Spark aggregates on the map side first, so ${BENCH.three_year_metrics.shuffle_gb} GB crosses the network instead of 844M trip rows.`,
  { x: L, y: 5.3, w: 6.2, h: 0.9, fontSize: 14 });
label(s, 7.4, 1.85, 5.23, "Every result is checked against a second method");
const chk = (a, b) => [td(a, { fontSize: 13.5 }), td(b, { fontSize: 13.5, bold: true, align: "right" })];
s.addTable([chk("Hand-computed fixtures (pytest)", "10 tests pass"),
  chk("Spark vs independent pandas", "0 / 76,162 cells differ"),
  chk("With vs without a combiner", "identical"),
  chk("DuckDB vs Spark: raw and clean counts", "equal"),
  chk("Spark vs MongoDB, zone-days", "0 / 191,990 differ"),
  chk("Streaming vs batch forecasts", "mean |Δ| 0.06")],
  { x: 7.4, y: 2.15, w: 5.23, colW: [3.13, 2.1], rowH: 0.42, margin: [0.04, 0, 0.04, 0], valign: "middle" });
label(s, 7.4, 5.0, 5.23, "A bug the checks caught");
T_(s, "Yellow “bad duration” rejects jumped about 20× in 2025: the new vendor writes dropoff = pickup. Rule fixed, 529,619 real trips recovered, pipeline re-run.",
  { x: 7.4, y: 5.3, w: 5.23, h: 1.1, fontSize: 14 });
source(s, "Dataproc 2.2, n2-standard-4 nodes, default settings. Out-of-memory kills confirmed in syslog (earlyoom).");
s.addNotes("Same Spark job, two setups. One 16 GB machine handles a month, but at three months or more it is killed for running out of memory. The 3-worker cluster does the full year in 397 seconds and all three years in about 20 minutes. Spark pre-aggregates on the map side, so under 1 GB crosses the network. Every result is checked against a second method, with zero mismatches. The checks also caught a real bug: the new vendor's trips were being thrown away. I fixed the rule, recovered 530,000 trips and re-ran everything.");

// ============ 8. Model & accuracy ============
pres.addSection({ title: "Results" });
s = content("Results", "06  MODEL", `The model cuts error ${gainBest.fhvhv}–${gainBest.yellow}% below the best simple rule`);
const models = [["gbt", "GBT"], ["linreg", "Linear reg."], ["same_hour_mean_4w", "4-week mean"], ["lag_168h", "Last week"],
  ["lag_1h", "Last hour"], ["lag_24h", "Yesterday"]];
s.addChart(pres.charts.BAR, ["fhvhv", "yellow"].map((k) => ({ name: SVC[k], labels: models.map((m) => m[1]),
  values: models.map((m) => +(100 * T[k]["mae_" + m[0]] / T[k].mean_actual).toFixed(1)) })), {
  x: L - 0.1, y: 1.7, w: 7.6, h: 4.85, barDir: "col", barGrouping: "clustered", ...chartText, chartColors: [HX.blue, HX.orange],
  showLegend: true, legendPos: "t", showTitle: true, title: "Mean absolute error as % of mean pickups, test year 2025",
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', dataLabelFontSize: 11,
  valAxisMinVal: 0, valAxisMaxVal: 35, valAxisHidden: true, valGridLine: { style: "none" }, barGapWidthPct: 55, catAxisLabelRotate: 0 });
const RX = 8.55, RW = 4.08;
label(s, RX, 1.85, RW, "Model");
T_(s, `Spark MLlib gradient-boosted trees (${M.gbt_params.maxIter} trees, depth ${M.gbt_params.maxDepth}). Features use only the past: recent demand, same hour last week, 4-week mean, calendar, holidays, weather.`,
  { x: RX, y: 2.15, w: RW, h: 1.35, fontSize: 13.5 });
label(s, RX, 3.75, RW, "Split by time, no shuffling");
[[21, HX.navy, "Train"], [3, "9AA5B1", ""], [12, HX.blue, "Test"]].reduce((x, [mo, col, t]) => {
  const w = RW * mo / 36;
  s.addShape(pres.shapes.RECTANGLE, { x, y: 4.08, w: w - 0.03, h: 0.38, fill: { color: col }, line: { color: col, width: 0 }, objectName: "split " + (t || "Validate") });
  if (t) T_(s, t, { x, y: 4.08, w: w - 0.03, h: 0.38, fontSize: 12, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
  return x + w;
}, RX);
T_(s, "Jan 2023 – Sep 2024  ·  validate Q4 2024  ·  test all of 2025", { x: RX, y: 4.52, w: RW, h: 0.3, fontSize: 12, color: HX.grey });
label(s, RX, 5.1, RW, "Error, pickups per zone-hour");
T_(s, [{ text: `HVFHV ${T.fhvhv.mae_gbt.toFixed(1)} vs ${T.fhvhv.mae_same_hour_mean_4w.toFixed(1)} (4-week mean). Yellow ${T.yellow.mae_gbt.toFixed(2)} vs ${T.yellow.mae_same_hour_mean_4w.toFixed(2)}.`, options: { breakLine: true } },
       { text: `Caveat: for HVFHV, linear regression has lower RMSE (${T.fhvhv.rmse_linreg.toFixed(1)} vs ${T.fhvhv.rmse_gbt.toFixed(1)}).`, options: { color: HX.grey, fontSize: 12 } }],
  { x: RX, y: 5.4, w: RW, h: 1.1, fontSize: 13.5, paraSpaceAfter: 4 });
s.addNotes(`The model is gradient-boosted trees in Spark MLlib, using only past information. It is trained on 2023 to September 2024 and tested on all of 2025. On the test year its error is ${T.fhvhv.mae_gbt.toFixed(1)} pickups per zone-hour for Uber/Lyft and ${T.yellow.mae_gbt.toFixed(1)} for yellow taxis: ${gainBest.fhvhv} to ${gainBest.yellow} percent lower than the strongest simple rule, the four-week average, and over 30 percent lower than "same as last hour". One caveat: linear regression has a lower RMSE for Uber/Lyft, so the trees miss more on a few very busy hours.`);

// ============ 9. Where it helps; hotspots ============
s = content("Results", "07  RESULTS", "Biggest gains at turning points; hotspots are only partly predictable");
s.addChart(pres.charts.LINE, ["fhvhv", "yellow"].map((k) => ({ name: SVC[k], labels: Array.from({ length: 24 }, (_, h) => String(h)),
  values: Q3.filter((r) => r.service === k).sort((a, b) => a.hour_of_day - b.hour_of_day).map((r) => r.gain_pct) })), {
  x: L - 0.1, y: 1.7, w: 7.1, h: 3.75, ...chartText, chartColors: [HX.blue, HX.orange], lineSize: 2, lineDataSymbol: "none",
  showLegend: true, legendPos: "t", showTitle: true, title: "Error reduction vs “last hour”, by hour of day (%)",
  valAxisMinVal: 0, valAxisMaxVal: 80, valAxisMajorUnit: 20, catAxisLabelFrequency: 3, catAxisTitle: "Hour of day",
  showCatAxisTitle: true, catAxisTitleFontSize: 12, catAxisTitleColor: HX.grey, catAxisTitleFontFace: "+mn-lt" });
const HXr = 8.2, HW = 4.43;
label(s, HXr, 1.85, HW, "Hotspots, test year 2025");
stat(s, HXr, 2.1, HW, pct(HOT.fhvhv.precision) + " / " + pct(HOT.yellow.precision), "of flagged hotspots were real (precision, HVFHV / yellow)", { capH: 0.5 });
stat(s, HXr, 3.3, HW, (100 * HOT.yellow.recall).toFixed(0) + "–" + pct(HOT.fhvhv.recall), "of actual hotspots were flagged an hour ahead (recall)", { capH: 0.5 });
const topHot = Q4.find((r) => r.service === "fhvhv");
T_(s, `Hotspot = pickups above the same hour's 8-week mean + 2σ, and ≥ 10. Most frequent: ${topHot.zone_name}, ${topHot.borough} (${fmt(topHot.hotspot_hours)} hours, ${Math.round(topHot.recall_pct)}% caught).`,
  { x: HXr, y: 4.55, w: HW, h: 0.9, fontSize: 12, color: HX.grey });
const rainM = Q2.find((r) => r.service === "fhvhv" && r.borough === "Manhattan").rain_vs_dry_pct;
const xmas = (k) => Q6.find((r) => r.service === k && r.holiday_name === "Christmas Day").vs_normal_pct;
label(s, L, 5.8, 5.75, "Weather");
T_(s, `Rain lifts HVFHV pickups ${rainM}% in Manhattan, but adding weather leaves the error unchanged (${T.fhvhv.mae_gbt.toFixed(2)} vs ${T.fhvhv.mae_gbt_noweather.toFixed(2)}).`,
  { x: L, y: 6.08, w: 5.75, h: 0.55, fontSize: 12.5 });
label(s, 6.88, 5.8, 5.75, "Holidays");
T_(s, `“Same hour last week” error rises to ${HOL.fhvhv.mae_lag_168h.toFixed(1)} on holidays (HVFHV); the model stays at ${HOL.fhvhv.mae_gbt.toFixed(1)}. Christmas: yellow ${String(xmas("yellow")).replace("-", "−")}% vs a normal day.`,
  { x: 6.88, y: 6.08, w: 5.75, h: 0.55, fontSize: 12.5 });
s.addNotes(`The model helps most at turning points: overnight and in the early-morning ramp-up. Hotspots are harder. When the model flags one, it is right about half the time, but it catches only ${pct(HOT.yellow.recall)} to ${pct(HOT.fhvhv.recall)} of hotspots an hour ahead; sudden events are not in past demand. Rain adds ${rainM} percent to Uber/Lyft in Manhattan, but weather does not improve a one-hour forecast, because the last hour already reflects it. Holidays are where simple rules break; the model stays stable.`);

// ============ 10. Market queries ============
s = content("Results", "08  WHAT THE QUERIES SHOW", "After the toll, ride-hail shifted out of Manhattan's core");
s.addChart(pres.charts.BAR, [{ name: "2025 vs 2024", labels: Q1.map((r) => (r.service === "fhvhv" ? "HVFHV" : "Yellow") + ", " + r.area),
  values: Q1.map((r) => r.yoy_change_pct) }], {
  x: L - 0.1, y: 1.6, w: 6.3, h: 3.05, barDir: "bar", ...chartText, chartColors: [HX.navy], showLegend: false,
  showTitle: true, title: "Pickups, 2025 vs 2024 (Jan 5 – Dec 31), % change", showValue: true, dataLabelPosition: "outEnd",
  dataLabelFormatCode: '+0.0"%";-0.0"%"', dataLabelFontSize: 12, valAxisHidden: true, valGridLine: { style: "none" },
  barGapWidthPct: 50, catAxisLabelPos: "low", valAxisMinVal: -12, valAxisMaxVal: 62, catAxisLabelFontSize: 13 });
// excerpt of queries/q6_holiday_effect.sql (the self-join step), so the query work is visible on a slide
label(s, L, 4.82, 6.1, "Query excerpt  ·  q6 holidays: self-join on ±1–2 weeks");
const SQL = ["SELECT x.service, x.date, x.holiday_name, x.pickups,",
  "       AVG(y.pickups) AS normal_same_weekday",
  "FROM daily x JOIN daily y",
  "  ON x.service = y.service AND y.holiday_name IS NULL",
  " AND datediff(y.date, x.date) IN (-14, -7, 7, 14)",
  "WHERE x.holiday_name IS NOT NULL",
  "GROUP BY x.service, x.date, x.holiday_name, x.pickups"];
s.addShape(pres.shapes.RECTANGLE, { x: L, y: 5.15, w: 6.1, h: 1.4, fill: { color: HX.lt }, line: { color: HX.lt, width: 0 },
  objectName: "code background" });
T_(s, SQL.map((t, i) => ({ text: t, options: { breakLine: i < SQL.length - 1 } })),
  { x: L + 0.15, y: 5.22, w: 5.85, h: 1.3, fontFace: "Courier New", fontSize: 10.5, color: HX.ink, objectName: "q6 SQL excerpt" });
const man = Q7.filter((r) => r.borough === "Manhattan");
s.addChart(pres.charts.LINE, [{ name: "Yellow share", labels: man.map((r) => String(r.year)), values: man.map((r) => r.yellow_share_pct) }], {
  x: 7.1, y: 1.7, w: 5.6, h: 2.95, ...chartText, chartColors: [HX.orange], lineSize: 2.5, lineDataSymbol: "circle",
  lineDataSymbolSize: 8, showLegend: false, showTitle: true, title: "Yellow taxi share of Manhattan pickups (%)",
  showValue: true, dataLabelPosition: "t", dataLabelFormatCode: "0.0", dataLabelFontSize: 12, valAxisMinVal: 20, valAxisMaxVal: 35,
  valAxisMajorUnit: 5 });
const q1 = (k, a) => Q1.find((r) => r.service === k && r.area === a).yoy_change_pct;
T_(s, [{ text: `Ride-hail fell ${Math.abs(q1("fhvhv", "Manhattan core")).toFixed(1)}% in Manhattan's core and grew ${q1("fhvhv", "rest of NYC").toFixed(1)}% elsewhere.`, options: { breakLine: true } },
       { text: `Yellow grew in both areas; its Manhattan share rose from ${man[0].yellow_share_pct.toFixed(0)}% to ${man[2].yellow_share_pct.toFixed(0)}%.` }],
  { x: 7.2, y: 4.85, w: 5.43, h: 1.2, fontSize: 14, paraSpaceAfter: 8 });
source(s, "Charts: Spark SQL q1, q7. All 7 queries (queries/) run on the 13.8M-row gold table, each < 20 s on the cluster. Associations, not causal. “Manhattan core” = TLC Yellow Zone.");
s.addNotes("Two findings from the SQL queries. After the January 2025 congestion toll, Uber/Lyft pickups fell about 4 percent in Manhattan's core and grew 4 percent elsewhere. Yellow taxis grew in both areas and are regaining share, from 26 to 32 percent of Manhattan pickups. The queries are Spark SQL on the gold table: joins to the weather, holiday and zone tables, self-joins like this holiday query, and window functions. Each runs in under 20 seconds on the cluster, because it reads the 13.8-million-row gold table, not raw trips. These are associations, not causal estimates.");

// ============ 11. Conclusions ============
pres.addSection({ title: "Conclusions" });
s = pres.addSlide({ masterName: "DARK", sectionTitle: "Conclusions" });
T_(s, "09  CONCLUSIONS", { x: L, y: 0.42, w: 6, h: 0.3, fontSize: 12, bold: true, color: HX.paleNavy, charSpacing: 1 });
T_(s, "Next-hour demand is predictable; surges are not yet", { x: L, y: 0.72, w: W, h: 0.75, fontSize: 28,
  fontFace: THEME.headFontFace, color: "FFFFFF" });
const ans = [["Next-hour pickups", "Yes", `${gainBest.fhvhv}–${gainBest.yellow}% lower error than the best simple rule and ${gainLast.yellow}–${gainLast.fhvhv}% lower than “last hour”, on an unseen year.`],
  ["Hotspots", "Partly", `Half of the flags are real, but only ${(100 * HOT.yellow.recall).toFixed(0)}–${pct(HOT.fhvhv.recall)} of hotspots are caught ahead.`],
  ["What drives it", "Routine", "Each zone's usual level for that hour, corrected by the last hour. Holidays need explicit flags; weather adds nothing at 1 hour."],
  ["Scale", "Cluster", "One 16 GB machine fails at three months of data; three workers process three years in about 20 minutes."]];
ans.forEach(([q, a, d], i) => {
  const y = 1.85 + i * 0.95;
  s.addShape(pres.shapes.LINE, { x: L, y: y - 0.12, w: 7.4, h: 0, line: { color: "3E5468", width: 0.75 } });
  T_(s, q, { x: L, y, w: 1.9, h: 0.75, fontSize: 13, color: HX.paleNavy });
  T_(s, a, { x: L + 1.95, y, w: 1.2, h: 0.75, fontSize: 18, fontFace: THEME.headFontFace, color: "FFFFFF" });
  T_(s, d, { x: L + 3.2, y, w: 4.2, h: 0.8, fontSize: 13, color: "E6EAEE" });
});
T_(s, "LIMITATIONS AND NEXT STEPS", { x: 8.75, y: 1.73, w: 3.88, h: 0.28, fontSize: 11.5, bold: true, color: HX.paleNavy, charSpacing: 1 });
T_(s, ["Pickups are completed trips, not unmet demand.", "The live feed is a replay; TLC publishes monthly.",
  "Atlas free tier (512 MB) holds a recent window; full history stays in GCS.",
  "Next: an events feed for surges, a 3–6 hour horizon where weather may help."].map((t, i, a) => ({ text: t,
  options: { bullet: { indent: 14 }, breakLine: i < a.length - 1 } })),
  { x: 8.75, y: 2.1, w: 3.88, h: 3.0, fontSize: 13, color: "E6EAEE", paraSpaceAfter: 8 });
s.addShape(pres.shapes.LINE, { x: L, y: 5.85, w: W, h: 0, line: { color: "3E5468", width: 0.75 } });
T_(s, [{ text: "Live dashboard   ", options: { color: HX.paleNavy, fontSize: 12 } },
       { text: DASH_URL, options: { color: "FFFFFF", fontSize: 14, bold: true, hyperlink: { url: "https://" + DASH_URL } } }],
  { x: L, y: 6.05, w: 7.4, h: 0.35 });
T_(s, [{ text: "Code and data notes   ", options: { color: HX.paleNavy, fontSize: 12 } },
       { text: REPO_URL, options: { color: "FFFFFF", fontSize: 14, bold: true, hyperlink: { url: "https://" + REPO_URL } } }],
  { x: L, y: 6.45, w: 7.4, h: 0.35 });
T_(s, "AI assistant use and its controls: CLAUDE.md, docs/AI_USAGE.md", { x: 8.75, y: 6.45, w: 3.88, h: 0.35, fontSize: 11.5,
  color: HX.paleNavy });
s.addNotes("To close the loop: next-hour pickups, yes, clearly better than simple rules on an unseen year. Hotspots, partly. What drives the forecast is each zone's usual level for that hour, corrected by the last hour. And it needs a cluster. The main limitations: pickups are not total demand, and the live feed is a replay. Now a quick look at the live dashboard and the repository.");

pres.writeFile({ fileName: OUT }).then(async () => {
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
});
