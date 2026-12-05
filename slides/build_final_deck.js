// Final presentation deck (story order requested for the final): problem -> approach -> data
// sources -> architecture -> layers & model -> analysis -> conclusions -> demo -> repo.
// Every number is read from the Dataproc outputs (model report, run report, query results).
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
const fmt = (n) => Math.round(n).toLocaleString("en-US");
const pctLower = (a, b) => (100 * (1 - a / b)).toFixed(0);
const FIG = (f) => path.join(ROOT, "figures", f);
const DASH_URL = "nyc-demand-dashboard-875391735355.us-east1.run.app";
const REPO_URL = "github.com/Minainsd/nyc-demand-intelligence";

const THEME = {
  name: "NYC Demand",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "14202B", lt1: "FFFFFF", dk2: "1C3144", lt2: "F1F3F5",
    accent1: "2A78D6", accent2: "EB6834", accent3: "0F7A45", accent4: "5F6B76",
    accent5: "D9DEE3", accent6: "52514E", hlink: "2A78D6", folHlink: "6250D6",
  },
};
const HX = { blue: "2A78D6", orange: "EB6834", grey: "9AA5B1", grid: "E4E3DF", ink2: "52514E", navy: "1C3144",
  lt2: "F1F3F5", green: "0F7A45" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "NYC Urban Mobility Demand Intelligence — Final";
pres.author = "Zifei Qu";
const C = pres.SchemeColor;

pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.3, w: 11.7, h: 1.6, fontSize: 44,
        bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.0, w: 11.7, h: 0.8, fontSize: 22,
        color: C.accent5, margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 1.2, y: 0.4, w: 11.5, h: 0.75, fontSize: 30,
        bold: true, color: C.text2, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "ADSP 32030  ·  Final project  ·  Zifei Qu", options: { x: 0.6, y: 7.0, w: 6, h: 0.3,
        fontSize: 10, color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 12.3, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: C.accent4, align: "right" },
});

function badge(s, n) {
  s.addShape(pres.shapes.OVAL, { x: 0.6, y: 0.525, w: 0.5, h: 0.5, fill: { color: C.text2 }, objectName: "section badge" });
  s.addText(String(n), { x: 0.6, y: 0.525, w: 0.5, h: 0.5, align: "center", valign: "middle", fontSize: 16,
    bold: true, color: C.background1, margin: 0, isTextBox: true });
}
function content(section, n, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  s.addText(title, { placeholder: "title" });
  if (n) badge(s, n);
  return s;
}
function card(s, x, y, w, h, head, body, opts = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: opts.fill || C.background2 },
    objectName: "card " + head });
  s.addText(head, { x: x + 0.25, y: y + 0.2, w: w - 0.5, h: 0.45, fontSize: opts.headSize || 17, bold: true,
    color: opts.headColor || C.text2, fontFace: THEME.headFontFace, margin: 0, valign: "top", isTextBox: true });
  s.addText(body, { x: x + 0.25, y: y + 0.72, w: w - 0.5, h: h - 0.87, fontSize: opts.size || 14, color: C.text1,
    margin: 0, valign: "top", paraSpaceAfter: 4, isTextBox: true });
}
function stat(s, x, y, w, big, label, dark, size = 40) {
  s.addText(big, { x, y, w, h: 0.85, fontSize: size, bold: true, fontFace: THEME.headFontFace,
    color: dark ? C.background1 : C.text2, margin: 0, isTextBox: true });
  s.addText(label, { x, y: y + 0.85, w, h: 0.6, fontSize: 13, color: dark ? C.accent5 : C.accent6, margin: 0,
    valign: "top", isTextBox: true });
}
const bullets = (items, o = {}) => items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, ...o } }));
const note = (s, text, y = 6.45) => s.addText(text, { x: 0.6, y, w: 12.1, h: 0.45, fontSize: 12, italic: true,
  color: C.accent4, margin: 0, valign: "top", isTextBox: true });
const chartText = { catAxisLabelColor: HX.ink2, valAxisLabelColor: HX.ink2, catAxisLabelFontFace: "+mn-lt",
  valAxisLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt", catAxisLabelFontSize: 11,
  valAxisLabelFontSize: 11, legendFontSize: 12, titleColor: "14202B", titleFontSize: 14,
  valGridLine: { color: HX.grid, size: 0.75 }, catGridLine: { style: "none" }, catAxisLineShow: true,
  valAxisLineShow: false, catAxisLineColor: "D9DEE3" };
function box(s, x, y, w, h, head, sub, fill, dark) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill },
    objectName: "arch " + head });
  s.addText([{ text: head, options: { bold: true, fontSize: 14, color: dark ? "FFFFFF" : "14202B", breakLine: true } },
             { text: sub, options: { fontSize: 11, color: dark ? "D9DEE3" : "52514E" } }],
    { x: x + 0.1, y, w: w - 0.2, h, align: "center", valign: "middle", margin: 0, isTextBox: true });
}
function arrow(s, x1, y1, x2, y2) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1, line: { color: C.accent4, width: 1.75, endArrowType: "triangle" }, objectName: "arrow" });
}

const cleanM = (RUN.counts.clean_rows / 1e6).toFixed(1);
const rawM = (RUN.counts.raw_rows / 1e6).toFixed(1);
const gainBest = { fhvhv: pctLower(T.fhvhv.mae_gbt, T.fhvhv.mae_same_hour_mean_4w),
                   yellow: pctLower(T.yellow.mae_gbt, T.yellow.mae_same_hour_mean_4w) };

// ============ 1. Title ============
pres.addSection({ title: "Problem" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Problem" });
s.addText("NYC Urban Mobility Demand Intelligence", { placeholder: "title" });
s.addText("Forecasting next-hour taxi and ride-hail pickups for all 263 NYC zones, and flagging hotspots",
  { placeholder: "body" });
stat(s, 0.8, 4.4, 3.6, rawM + "M", "trips, 2023–2025, processed on a Spark cluster", true);
stat(s, 4.8, 4.4, 3.6, gainBest.fhvhv + "–" + gainBest.yellow + "%", "lower error than the strongest naive forecast", true);
stat(s, 8.8, 4.4, 3.6, "3 platforms", "Dataproc · MongoDB Atlas · Cloud Run, end to end", true);
s.addText("Zifei Qu  ·  ADSP 32030 Scalable Data Systems  ·  December 2026", { x: 0.8, y: 6.6, w: 11.7, h: 0.4,
  fontSize: 14, color: C.accent5, margin: 0, isTextBox: true });

// ============ 2. Problem ============
s = content("Problem", 1, "The problem: where will riders need a car in the next hour?");
s.addText([
  { text: "Question", options: { bold: true, fontSize: 16, color: C.accent4, breakLine: true } },
  { text: "Can historical NYC taxi and ride-hail trip records forecast next-hour pickups by taxi zone and flag emerging demand hotspots?",
    options: { fontSize: 22, color: C.text2, fontFace: THEME.headFontFace, breakLine: true } },
  { text: " ", options: { fontSize: 10, breakLine: true } },
  { text: "Users", options: { bold: true, fontSize: 16, color: C.accent4, breakLine: true } },
  { text: "Fleet operators and city transportation planners deciding where vehicles and curb space are needed.",
    options: { fontSize: 16, color: C.text1 } },
], { x: 0.6, y: 1.55, w: 6.2, h: 4.6, valign: "top", margin: 0, isTextBox: true });
card(s, 7.2, 1.55, 5.55, 2.2, "Success looks like",
  bullets(["Beat simple rules people already use (last hour, last week, 4-week average) on a year the model never saw.",
           "Flag zones that will be unusually busy next hour."]));
card(s, 7.2, 4.0, 5.55, 2.2, "Why it is a big-data problem",
  bullets(["~280M trips per year, 2 feeds with different schemas.",
           "263 zones × 26,304 hours × 2 services = 13.8M series points to model and serve."]));

// ============ 3. Approach ============
pres.addSection({ title: "Approach" });
s = content("Approach", 2, "How we solve it: four steps");
const steps = [
  ["1  Collect", "TLC trips (3 years) + hourly weather + US holidays into GCS, untouched"],
  ["2  Model the grain", "Clean, then aggregate to one row per service × zone × hour, zero-filled"],
  ["3  Learn & test", "Spark MLlib GBT vs naive rules; train 2023–24, test all of 2025"],
  ["4  Serve & update", "MongoDB Atlas + Cloud Run dashboard; Structured Streaming refreshes forecasts"],
];
steps.forEach(([h, b], i) => {
  const x = 0.6 + i * 3.1;
  s.addShape(pres.shapes.CHEVRON, { x, y: 1.8, w: 2.95, h: 1.0, fill: { color: i < 3 ? C.text2 : C.accent1 },
    objectName: "step " + h });
  s.addText(h, { x: x + 0.5, y: 1.8, w: 2.2, h: 1.0, fontSize: 16, bold: true, color: C.background1, valign: "middle",
    margin: 0, isTextBox: true });
  s.addText(b, { x, y: 3.0, w: 2.9, h: 1.3, fontSize: 14, color: C.text1, valign: "top", margin: 0, isTextBox: true });
});
card(s, 0.6, 4.55, 12.15, 1.7, "Guard rails used throughout",
  "Every transformation is checked on a small hand-computed sample before it runs at scale; every cluster run is checked " +
  "with exact identities (raw − rejected = clean, rows = grid, Σ pickups = trips). Results are labelled local vs cluster.");

// ============ 4. Data sources ============
pres.addSection({ title: "Data" });
s = content("Data", 3, "Data sources");
card(s, 0.6, 1.55, 4.0, 3.9, "NYC TLC trip records",
  bullets([`Yellow taxi + HVFHV (Uber/Lyft), Jan 2023 – Dec 2025`, `72 monthly Parquet files, 19.7 GB`,
           `${rawM}M trips → ${cleanM}M after cleaning`, "Pickup time and zone, distance, fare", "Pickups = completed trips, not total demand"]), { size: 14 });
card(s, 4.85, 1.55, 3.85, 3.9, "Hourly weather (2nd source)",
  bullets(["Open-Meteo historical archive (ERA5), Central Park", "Temperature, precipitation, snow, wind",
           "26,304 hours, 0 gaps; NYC wall-clock hours like TLC", "Joined 1:1 to the hour dimension"]), { size: 14 });
card(s, 8.95, 1.55, 3.8, 3.9, "US federal holidays (3rd)",
  bullets(["Computed by rule (5 U.S.C. 6103), incl. observed weekday", "Plus day-before / day-after flags",
           "840 holiday hours in 2023–2025"]), { size: 14 });
stat(s, 0.6, 5.55, 4.0, fmt(RUN.counts.zone_hour_rows), "modelling rows = 2 × 263 zones × 26,304 hours");
stat(s, 4.85, 5.55, 3.85, "99.90%", "of trips kept after 5 reject rules");


// ============ 5–7. EDA (local DuckDB, notebooks/eda_duckdb.ipynb) ============
// Numbers not in the run report are copied from the notebook's printed outputs.
pres.addSection({ title: "EDA" });
const edaNote = "Local DuckDB on the raw Parquet (72 file footers + column scans) and the 3-year gold table — notebooks/eda_duckdb.ipynb";
const img = (s, f, x, y, w, pw, ph, alt) => s.addImage({ path: FIG(f), x, y, w, h: w * ph / pw, altText: alt });
s = content("EDA", 4, "EDA: the raw data is complete, but its schema drifts");
img(s, "eda2_missing_values.png", 0.6, 1.4, 12.15, 2568, 809,
  "Missing values by month: yellow passenger_count rises from 2% to 28%; HVFHV on_scene_datetime drops to 0% in 2025");
stat(s, 0.6, 5.35, 3.8, fmt(RUN.counts.raw_rows), "raw trips counted by DuckDB from the file footers = Spark on Dataproc", false, 30);
stat(s, 4.75, 5.35, 3.8, "0 nulls", "in the 6 columns the pipeline uses; nulls sit in unused columns", false, 30);
stat(s, 8.9, 5.35, 3.85, "4 schema changes", "INT32/INT64 zone ids, DOUBLE/INT64 counts, 2 spellings of airport_fee, new 2025 fee column", false, 30);

s = content("EDA", 4, "EDA: outliers are rare, and almost all are in yellow");
img(s, "eda3_duration_distance.png", 0.9, 1.35, 11.5, 2568, 877,
  "Share of trips by duration and distance bin, January 2024, log scale; tails are tiny and mostly yellow");
card(s, 0.6, 5.4, 6.0, 1.45, "Extremes in the raw files (yellow)",
  "312,722-mile trip, 9,455-minute trip, negative durations, fares from −$990 to $325,478. HVFHV max: 418 miles.", { size: 13 });
card(s, 6.85, 5.4, 5.9, 1.45, "So: explicit reject rules, counted",
  "Rules drop 0.6% of yellow and 0.01% of HVFHV trips (3 years). DuckDB re-implementation: same kept counts as Spark, diff 0.", { size: 13 });

s = content("EDA", 4, "EDA → design: demand is sparse, concentrated and weekly");
img(s, "eda5_zone_hour_distribution.png", 0.6, 1.35, 5.9, 1852, 817,
  "Pickups per zone-hour: 52% of yellow zone-hours are zero, 4% of HVFHV");
img(s, "eda7_weekly_rhythm.png", 0.6, 4.15, 5.9, 2554, 767,
  "Mean pickups per zone-hour by weekday and hour: commute peaks on weekdays, late Friday and Saturday nights");
const dh = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HX.navy }, fontSize: 12.5 } });
const dr = (a, b) => [{ text: a, options: { fontSize: 12, color: "14202B", fill: { color: HX.lt2 } } },
                      { text: b, options: { fontSize: 12, color: "14202B" } }];
s.addTable([[dh("What the data showed"), dh("Design decision")],
  dr("52% of yellow zone-hours have 0 pickups", "Zero-filled service × zone × hour grid, so lags stay exact"),
  dr("81% of yellow zone-hours have < 10", "A hotspot also needs ≥ 10 pickups"),
  dr("Strong weekly rhythm", "Lags 1 h / 24 h / 168 h + 4-week same-hour mean; 8-week hotspot reference"),
  dr("Half of yellow pickups from 15 zones; HVFHV needs 57", "Thresholds per service × zone × hour, never city-wide"),
  dr("Schema drift across monthly files", "Read each file, cast to one schema, then union"),
  dr("Helix: dropoff = pickup on every trip", "Keep the trip, set duration to null")],
  { x: 6.8, y: 1.45, w: 5.95, colW: [2.75, 3.2], border: { type: "solid", pt: 0.75, color: "D9DEE3" },
    margin: [0.05, 0.08, 0.05, 0.08], valign: "middle" });
stat(s, 6.8, 4.55, 2.85, "15 zones", "give half of all yellow pickups (top 10 = 37%)", false, 32);
stat(s, 9.9, 4.55, 2.85, "57 zones", "give half of all HVFHV pickups (top 10 = 13%)", false, 32);
note(s, edaNote, 6.5);

// ============ 5. Architecture ============
pres.addSection({ title: "Architecture" });
s = content("Architecture", 5, "Architecture: three cloud platforms, end to end");
box(s, 0.6, 1.45, 2.3, 0.75, "US holidays", "rule-based, computed in Spark", HX.lt2);
box(s, 0.6, 2.45, 2.3, 0.75, "TLC trips", "monthly Parquet", HX.lt2);
box(s, 0.6, 3.45, 2.3, 0.75, "Open-Meteo", "hourly weather", HX.lt2);
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 3.35, y: 1.25, w: 5.6, h: 4.75, rectRadius: 0.08, fill: { color: "EAF2FB" },
  line: { color: HX.blue, width: 1 }, objectName: "gcp boundary" });
s.addText("Google Cloud · us-east1", { x: 3.55, y: 1.32, w: 4, h: 0.35, fontSize: 12, bold: true, color: HX.blue,
  margin: 0, isTextBox: true });
box(s, 3.6, 2.0, 2.2, 0.85, "GCS raw/", "byte-for-byte copies", "FFFFFF");
box(s, 6.45, 1.85, 2.3, 0.95, "Dataproc · Spark", "clean · aggregate · MLlib", HX.navy, true);
box(s, 6.45, 3.15, 2.3, 0.95, "GCS silver / gold", "trips · zone-hour · forecasts", "FFFFFF");
box(s, 3.6, 3.15, 2.2, 0.95, "Structured Streaming", "hourly windows → forecast", HX.navy, true);
box(s, 3.6, 4.75, 5.15, 1.0, "Cloud Run · Streamlit dashboard", "public URL, secret from Secret Manager", HX.blue, true);
box(s, 9.6, 2.4, 3.15, 2.2, "MongoDB Atlas", "zone_daily · forecasts · hotspots · live_forecasts · Atlas Search", "E6F4EC");
arrow(s, 2.9, 1.75, 6.45, 1.95);      // holidays -> Spark
arrow(s, 2.9, 2.75, 3.6, 2.5);        // TLC -> raw
arrow(s, 2.9, 3.75, 3.6, 2.8);        // weather -> raw
arrow(s, 5.8, 2.4, 6.45, 2.4);        // raw -> Spark
arrow(s, 7.6, 2.8, 7.6, 3.15);        // Spark -> gold
arrow(s, 4.7, 2.85, 4.7, 3.15);       // raw (replayed trips) -> streaming
arrow(s, 6.45, 3.62, 5.8, 3.62);      // gold (model, history) -> streaming
arrow(s, 8.75, 3.4, 9.6, 3.2);        // gold -> Atlas (export)
arrow(s, 4.7, 4.1, 9.6, 4.45);        // streaming -> Atlas (live forecasts)
arrow(s, 10.6, 4.6, 8.75, 5.2);       // Atlas -> Cloud Run
note(s, "Batch: TLC → GCS → Spark → gold → Atlas.  Live: replayed trips → Structured Streaming → next-hour forecast → Atlas → dashboard.", 6.25);

// ============ 6. Layers & grain ============
pres.addSection({ title: "Layers & model" });
s = content("Layers & model", 6, "Layers: one grain and one key per table");
const hdr = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HX.navy }, fontSize: 13 } });
const row = (cells) => cells.map((t, i) => ({ text: t, options: { fontSize: 12.5, color: "14202B", bold: i === 0,
  fill: { color: i === 0 ? HX.lt2 : "FFFFFF" } } }));
s.addTable([
  [hdr("Layer · table"), hdr("One row ="), hdr("Key"), hdr("Size")],
  row(["raw · TLC Parquet", "one recorded trip, untouched", "file", "19.7 GB"]),
  row(["silver · trips_clean", "one cleaned trip", "partitioned service / year / month", fmt(RUN.counts.clean_rows)]),
  row(["gold · dim_zone / dim_hour", "one zone / one hour (calendar, holiday, weather)", "zone_id / pickup_hour", "263 / 26,304"]),
  row(["gold · zone_hour_demand", "service × zone × hour, zero-filled", "(service, pu_zone, pickup_hour)", fmt(RUN.counts.zone_hour_rows)]),
  row(["gold · forecasts / hotspots", "service × zone × hour, model outputs", "same + model_version", "5.8M"]),
  row(["Atlas · zone_daily", "service × zone × day, 24 hours embedded", "\"svc|zone|date\"", "191,990 (2025)"]),
], { x: 0.6, y: 1.5, w: 12.15, colW: [3.0, 3.85, 3.3, 2.0], border: { type: "solid", pt: 0.75, color: "D9DEE3" },
  margin: [0.05, 0.1, 0.05, 0.1], rowH: 0.47, valign: "middle" });
card(s, 0.6, 4.95, 5.95, 1.4, "Why zero-fill",
  "Hours with no pickups are rows with 0, so “168 rows back” is exactly one week back: lag features are correct.", { size: 13 });
card(s, 6.8, 4.95, 5.95, 1.4, "What crosses the shuffle",
  "Key (service, zone, hour). Map-side partial aggregation sends partial counts, not 844M trips: 0.9 GB shuffled.", { size: 13 });

// ============ 7. Scale ============
s = content("Layers & model", 6, "Big data: a single machine fails, a cluster finishes");
const bh = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HX.navy }, fontSize: 14 } });
const br = (cells) => cells.map((t, i) => ({ text: t, options: { fontSize: 14, color: /killed/.test(t) ? "B3261E" : "14202B",
  bold: i === 0 || /killed/.test(t), fill: { color: i === 0 ? HX.lt2 : "FFFFFF" } } }));
s.addTable([[bh("Same Spark job, input"), bh("1 machine (4 vCPU, 16 GB)"), bh("1 master + 3 workers")],
  ...BENCH.rows.map((r) => br([r.data, r.single_node, /844M/.test(r.data) ? fmt(RUN.counts.runtime_sec) + " s" : r.cluster_3w]))],
  { x: 0.6, y: 1.55, w: 7.6, colW: [2.9, 2.5, 2.2], border: { type: "solid", pt: 0.75, color: "D9DEE3" },
    margin: [0.06, 0.12, 0.06, 0.12], rowH: 0.55, valign: "middle" });
stat(s, 8.8, 1.6, 3.9, "397 s", "full year 2024 (280M trips) on the cluster — the single node was killed by the OS");
stat(s, 8.8, 3.15, 3.9, fmt(RUN.counts.runtime_sec) + " s", "all 3 years, 844M trips, 13.8M output rows");
stat(s, 8.8, 4.7, 3.9, "4.1 GB", "spilled to disk in the 3-year run; peak executor heap 5.5 GB");
note(s, "Dataproc 2.2, default settings. Failure cause confirmed in syslog: earlyoom “ProcessKilledDueToMemoryPressure”. A tuned single node might finish slowly.");

// ============ 8. Validation & data quality ============
s = content("Layers & model", 6, "Checked before trusted — and a data bug we found");
card(s, 0.6, 1.55, 5.95, 4.75, "Validation",
  bullets(["Hand-computed fixtures: every reject rule, hour boundary, zero-filled hour, cross-year lag, holiday, weather join, hotspot threshold (10 tests).",
           "Spark vs independent pandas: 0 mismatches in 76,162 cells.",
           "Same result with and without a combiner.",
           "Spark SQL vs MongoDB aggregation: 0 mismatches in 191,990 zone-days.",
           "Live stream vs batch forecasts: mean |Δ| 0.06 pickups."]), { size: 14 });
card(s, 6.8, 1.55, 5.95, 4.75, "Bug found: a new 2025 vendor",
  bullets(["Quality report: yellow “bad duration” rejects jumped ~20×.",
           "Raw files: new vendor 7 (Helix) writes dropoff = pickup on every trip; distance and fare are normal.",
           "Rule changed: zero duration with distance and fare is kept (duration = null).",
           "Recovered 529,619 real trips (1.6% of 2025 yellow) and re-ran the whole pipeline."]), { size: 14, fill: "FFF4EC" });

// ============ 9. Model ============
s = content("Layers & model", 6, "The model: Spark MLlib gradient-boosted trees");
card(s, 0.6, 1.55, 4.0, 4.7, "Features (all from the past)",
  bullets(["Recent demand: last 1, 2, 24 h; 24 h mean", "Pattern: same hour last week, 4-week same-hour mean",
           "Calendar: hour, weekday, month, holiday ± 1 day", "Weather: temp, rain, snow, wind",
           "Zone level (train period only), service, after congestion pricing"]), { size: 14 });
s.addText("Time split — no shuffling", { x: 4.9, y: 1.6, w: 7.8, h: 0.4, fontSize: 17, bold: true, color: C.text2,
  fontFace: THEME.headFontFace, margin: 0, isTextBox: true });
[["Train", "2023-01 → 2024-09", fmt(M.rows.train) + " rows", 4.9, 4.2, HX.navy],
 ["Validate", "2024 Q4", fmt(M.rows.valid), 9.15, 1.2, HX.grey],
 ["Test", "all of 2025", fmt(M.rows.test), 10.4, 2.35, HX.blue]].forEach(([h, d, n, x, w, col]) => {
  s.addShape(pres.shapes.RECTANGLE, { x, y: 2.15, w, h: 0.75, fill: { color: col }, objectName: "split " + h });
  s.addText([{ text: h, options: { bold: true, fontSize: 13, color: "FFFFFF", breakLine: true } },
             { text: d, options: { fontSize: 11, color: "FFFFFF" } }],
    { x, y: 2.15, w, h: 0.75, align: "center", valign: "middle", margin: 0, isTextBox: true });
  s.addText(n, { x, y: 2.95, w, h: 0.3, fontSize: 11, color: C.accent6, align: "center", margin: 0, isTextBox: true });
});
card(s, 4.9, 3.55, 7.85, 2.7, "Compared on the test year",
  bullets(["GBT (60 trees, depth 6), GBT without weather (ablation), linear regression",
           "Naive rules: last hour, same hour yesterday, same hour last week, 4-week same-hour mean",
           `Training: ~25 min per GBT on 3 workers; outputs ${fmt(M.rows.valid + M.rows.test)} forecast rows`]), { size: 14 });

// ============ 10. Results ============
pres.addSection({ title: "Analysis" });
s = content("Analysis", 7, `Result: ${gainBest.fhvhv}–${gainBest.yellow}% lower error than the best naive rule`);
const models = [["gbt", "GBT (MLlib)"], ["linreg", "Linear regression"], ["same_hour_mean_4w", "4-week same-hour mean"],
  ["lag_168h", "Same hour last week"], ["lag_1h", "Last hour"], ["lag_24h", "Same hour yesterday"]];
const short = { gbt: "GBT", linreg: "Lin. reg.", same_hour_mean_4w: "4-wk mean", lag_168h: "Last week", lag_1h: "Last hour", lag_24h: "Yesterday" };
s.addChart(pres.charts.BAR, ["fhvhv", "yellow"].map((k) => ({
  name: k === "fhvhv" ? "HVFHV (Uber/Lyft)" : "Yellow taxi", labels: models.map((m) => short[m[0]]),
  values: models.map((m) => +(100 * T[k]["mae_" + m[0]] / T[k].mean_actual).toFixed(1)) })), {
  x: 0.6, y: 1.45, w: 7.9, h: 5.3, barDir: "col", barGrouping: "clustered", ...chartText, chartColors: [HX.blue, HX.orange],
  showLegend: true, legendPos: "t", showTitle: true, title: "Error (MAE) as % of mean pickups — test year 2025, every zone-hour",
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', dataLabelColor: HX.ink2, dataLabelFontSize: 11,
  dataLabelFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 35, barGapWidthPct: 60, catAxisLabelFontSize: 12, catAxisLabelRotate: 0 });
const mr = (cells, b) => cells.map((t, i) => ({ text: t, options: { fontSize: 13, bold: !!b, align: i ? "right" : "left",
  color: "14202B", fill: { color: b ? HX.lt2 : "FFFFFF" } } }));
s.addTable([mr(["MAE, pickups / zone-hour", "HVFHV", "Yellow"], true),
  mr(["Mean actual", T.fhvhv.mean_actual.toFixed(1), T.yellow.mean_actual.toFixed(1)]),
  ...models.map(([k, l]) => mr([l, T.fhvhv["mae_" + k].toFixed(2), T.yellow["mae_" + k].toFixed(2)], k === "gbt"))],
  { x: 8.85, y: 1.55, w: 3.9, colW: [2.3, 0.8, 0.8], border: { type: "solid", pt: 0.75, color: "D9DEE3" },
    margin: [0.05, 0.08, 0.05, 0.08], rowH: 0.4 });
s.addText(bullets([`${pctLower(T.fhvhv.mae_gbt, T.fhvhv.mae_lag_1h)}% / ${pctLower(T.yellow.mae_gbt, T.yellow.mae_lag_1h)}% lower error than “last hour”.`,
  `RMSE caveat: for HVFHV linear regression has lower RMSE (${T.fhvhv.rmse_linreg.toFixed(1)} vs ${T.fhvhv.rmse_gbt.toFixed(1)}) — GBT misses more on a few very busy zone-hours.`],
  { fontSize: 13, color: C.text1, paraSpaceAfter: 6 }), { x: 8.85, y: 5.0, w: 3.9, h: 1.8, margin: 0, valign: "top", isTextBox: true });

// ============ 11. Where it helps + second source ============
s = content("Analysis", 7, "Where the model helps; what weather and holidays did");
s.addChart(pres.charts.LINE, ["fhvhv", "yellow"].map((k) => ({
  name: k === "fhvhv" ? "HVFHV (Uber/Lyft)" : "Yellow taxi", labels: Array.from({ length: 24 }, (_, h) => String(h)),
  values: Q3.filter((r) => r.service === k).sort((a, b) => a.hour_of_day - b.hour_of_day).map((r) => r.gain_pct) })), {
  x: 0.6, y: 1.45, w: 7.4, h: 4.9, ...chartText, chartColors: [HX.blue, HX.orange], lineSize: 2, lineDataSymbol: "none",
  showLegend: true, legendPos: "t", showTitle: true, title: "Error reduction vs “last hour”, by hour of day (%)",
  valAxisMinVal: 0, valAxisMaxVal: 80, catAxisLabelFrequency: 3 });
note(s, "Biggest gains at turning points (night, early morning ramp-up); smallest mid-afternoon, when demand is flat.", 6.4);
const rain = (k, w) => M.test_rain.find((r) => r.service === k && r.is_rain === w);
const hol = (k) => M.test_holiday.find((r) => r.service === k && r.is_holiday === true);
card(s, 8.35, 1.5, 4.4, 2.3, "Weather: no forecast gain",
  `Rain lifts HVFHV pickups ${Q2.find((r) => r.service === "fhvhv" && r.borough === "Manhattan").rain_vs_dry_pct}% in Manhattan, yet GBT with vs without weather: ` +
  `${T.fhvhv.mae_gbt.toFixed(2)} vs ${T.fhvhv.mae_gbt_noweather.toFixed(2)}. Last hour already reflects the rain.`, { size: 13 });
card(s, 8.35, 4.0, 4.4, 2.3, "Holidays: where naive rules break",
  `On holidays “same hour last week” error is ${hol("fhvhv").mae_lag_168h.toFixed(1)} (HVFHV); the GBT stays at ${hol("fhvhv").mae_gbt.toFixed(1)}. ` +
  `Christmas: yellow ${Q6.find((r) => r.service === "yellow" && r.holiday_name === "Christmas Day").vs_normal_pct}%, HVFHV ` +
  `${Q6.find((r) => r.service === "fhvhv" && r.holiday_name === "Christmas Day").vs_normal_pct}% vs a normal day.`, { size: 13 });

// ============ 12. Hotspots ============
s = content("Analysis", 7, "Hotspots: right half the time, most surges unannounced");
stat(s, 0.6, 1.55, 2.9, (100 * HOT.fhvhv.precision).toFixed(0) + "%", "of predicted HVFHV hotspots were real (precision)");
stat(s, 0.6, 3.05, 2.9, (100 * HOT.fhvhv.recall).toFixed(0) + "%", "of actual HVFHV hotspots caught an hour ahead (recall)");
stat(s, 0.6, 4.55, 2.9, (100 * HOT.yellow.recall).toFixed(0) + "%", `yellow recall (precision ${(100 * HOT.yellow.precision).toFixed(0)}%)`);
const top = Q4.filter((r) => r.service === "fhvhv").slice(0, 8).reverse();
s.addChart(pres.charts.BAR, [
  { name: "Hotspot hours", labels: top.map((r) => r.zone_name), values: top.map((r) => r.hotspot_hours) },
  { name: "Caught by model", labels: top.map((r) => r.zone_name), values: top.map((r) => r.caught_by_model) }], {
  x: 3.8, y: 1.45, w: 8.95, h: 4.85, barDir: "bar", barGrouping: "clustered", ...chartText, chartColors: [HX.grey, HX.blue],
  showLegend: true, legendPos: "t", showTitle: true, title: "HVFHV zones most often in hotspot state, 2025 (zone-hours)",
  showValue: true, dataLabelPosition: "outEnd", dataLabelColor: HX.ink2, dataLabelFontSize: 10, dataLabelFontFace: "+mn-lt",
  valAxisHidden: true, valGridLine: { style: "none" }, barGapWidthPct: 40, catAxisLabelFontSize: 11 });
note(s, "Hotspot = pickups > zone's same-hour mean of the previous 8 weeks + 2σ and ≥ 10.  Example: Times Square goes to ~0 after 6 PM on Dec 31 (ball-drop closure) — lags cannot see that coming.");

// ============ 13. Congestion pricing & market ============
s = content("Analysis", 7, "What the data says about the market");
s.addChart(pres.charts.BAR, [{ name: "2025 vs 2024", labels: Q1.map((r) => (r.service === "fhvhv" ? "HVFHV" : "Yellow") + " · " + r.area),
  values: Q1.map((r) => r.yoy_change_pct) }], {
  x: 0.6, y: 1.45, w: 6.0, h: 4.8, barDir: "bar", ...chartText, chartColors: [HX.navy], showLegend: false, showTitle: true,
  title: "Pickups, 2025 vs 2024 (Jan 5 – Dec 31), % change", showValue: true, dataLabelPosition: "outEnd",
  dataLabelFormatCode: '0.0"%"', dataLabelColor: HX.ink2, dataLabelFontSize: 11, dataLabelFontFace: "+mn-lt",
  valAxisHidden: true, valGridLine: { style: "none" }, barGapWidthPct: 50, catAxisLabelPos: "low", valAxisMinVal: -12, valAxisMaxVal: 60 });
const man = Q7.filter((r) => r.borough === "Manhattan");
s.addChart(pres.charts.LINE, [{ name: "Yellow share of Manhattan pickups", labels: man.map((r) => String(r.year)),
  values: man.map((r) => r.yellow_share_pct) }], {
  x: 6.9, y: 1.45, w: 5.85, h: 3.2, ...chartText, chartColors: [HX.orange], lineSize: 2.5, lineDataSymbol: "circle",
  lineDataSymbolSize: 8, showLegend: false, showTitle: true, title: "Yellow taxi share of Manhattan pickups (%)",
  showValue: true, dataLabelPosition: "t", dataLabelFormatCode: '0.0', dataLabelFontFace: "+mn-lt", dataLabelColor: HX.ink2,
  valAxisMinVal: 20, valAxisMaxVal: 35 });
s.addText(bullets(["Congestion toll (from Jan 5, 2025): ride-hail fell in Manhattan's core and grew elsewhere — an ~8-point gap.",
  "Yellow cabs grew everywhere and are regaining share. Associations, not causal estimates."],
  { fontSize: 13, color: C.text1, paraSpaceAfter: 6 }), { x: 6.9, y: 4.8, w: 5.85, h: 1.5, margin: 0, valign: "top", isTextBox: true });
note(s, "“Manhattan core” = TLC Yellow Zone (Manhattan below ~96th St), a proxy for the tolled area (below 60th St).");

// ============ 14. Conclusions ============
pres.addSection({ title: "Conclusions" });
s = content("Conclusions", 8, "Conclusions: closing the loop");
card(s, 0.6, 1.55, 6.3, 4.75, "Answer to the question",
  bullets([`Next-hour pickups: yes. GBT error is ${gainBest.fhvhv}–${gainBest.yellow}% below the strongest naive rule and ~${pctLower(T.yellow.mae_gbt, T.yellow.mae_lag_1h)}–${pctLower(T.fhvhv.mae_gbt, T.fhvhv.mae_lag_1h)}% below “last hour”, on a year it never saw.`,
           `Hotspots: partly. Half of flagged hotspots are real, but only ${(100 * HOT.yellow.recall).toFixed(0)}–${(100 * HOT.fhvhv.recall).toFixed(0)}% are caught ahead.`,
           "What drives it: each zone's usual same-hour level, corrected by the last hour. Holidays need explicit flags.",
           "Weather moves demand but does not improve a 1-hour-ahead forecast.",
           "It needs a cluster: one 16 GB machine cannot process even a quarter of a year with this job."]), { size: 14 });
card(s, 7.15, 1.55, 5.6, 4.75, "Limitations & next steps",
  bullets(["Pickups ≠ demand (unmet requests unseen).", "Live feed is a replay: TLC publishes monthly.",
           "Atlas free tier (512 MB) holds a recent window; full history stays in GCS.",
           "Next: events feed for surges; 3–6 h horizon where weather helps; log-scale target for big zones."]),
  { size: 14, fill: "FFF4EC" });

// ============ 15. Demo ============
pres.addSection({ title: "Demo" });
s = content("Demo", 9, "Live demo");
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.6, y: 1.55, w: 12.15, h: 1.1, rectRadius: 0.08, fill: { color: C.text2 },
  objectName: "demo url" });
s.addText([{ text: "Dashboard  ", options: { bold: true, color: C.accent5, fontSize: 16 } },
           { text: DASH_URL, options: { color: "FFFFFF", fontSize: 22, bold: true, hyperlink: { url: "https://" + DASH_URL } } }],
  { x: 0.9, y: 1.55, w: 11.6, h: 1.1, valign: "middle", margin: 0, isTextBox: true });
[["1  Live forecast", "Streaming output: newest complete hour, next-hour forecasts for 526 zone-services, predicted hotspots."],
 ["2  Zone explorer", "Atlas Search autocomplete → a zone's 2025 daily pickups → one day: actual vs GBT vs last hour."],
 ["3  Hotspots", "MongoDB aggregation pipeline live: zones most often in hotspot state, precision and recall."],
 ["4  Model & scale", "Test-year errors vs naive rules; single machine vs cluster."]].forEach(([h, b], i) => {
  const x = 0.6 + (i % 2) * 6.15, y = 2.95 + Math.floor(i / 2) * 1.75;
  card(s, x, y, 6.0, 1.55, h, b, { size: 13 });
});
note(s, "Behind it: Spark Structured Streaming on Dataproc wrote the live forecasts into Atlas; the app reads only Atlas.", 6.5);

// ============ 16. Repo & AI usage ============
pres.addSection({ title: "Repo" });
s = content("Repo", 10, "Repository walk-through and how Claude was controlled");
s.addText([{ text: REPO_URL, options: { bold: true, fontSize: 18, color: C.accent1, hyperlink: { url: "https://" + REPO_URL } } }],
  { x: 0.6, y: 1.4, w: 12, h: 0.5, margin: 0, isTextBox: true });
const rh = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HX.navy }, fontSize: 13 } });
const rr = (a, b) => [{ text: a, options: { fontSize: 12.5, bold: true, fontFace: "Courier New", fill: { color: HX.lt2 } } },
                      { text: b, options: { fontSize: 12.5 } }];
s.addTable([[rh("Path"), rh("What it is")],
  rr("README.md · FINDINGS.md", "overview, architecture, how to reproduce · conclusions"),
  rr("jobs/", "Spark jobs: ingest, build_tables, train_model, stream_forecast …"),
  rr("notebooks/eda_duckdb.ipynb", "EDA with DuckDB: nulls, schema drift, outliers, zone-hours"),
  rr("queries/  +  results/", "7 Spark SQL analysis queries and their outputs"),
  rr("scripts/dataproc.sh", "every cloud step: create · build · train · stream · delete"),
  rr("tests/", "hand-computed fixtures (pytest)"),
  rr("app/", "Streamlit dashboard + Dockerfile (Cloud Run)"),
  rr("WORKLOG.md", "every run, problem and fix, step by step")],
  { x: 0.6, y: 2.05, w: 7.3, colW: [2.9, 4.4], border: { type: "solid", pt: 0.75, color: "D9DEE3" },
    margin: [0.05, 0.1, 0.05, 0.1], rowH: 0.48 });
card(s, 8.2, 2.05, 4.55, 4.25, "Claude Code, under control",
  bullets(["CLAUDE.md: standing rules (plan first, hand-checked tests, label local vs cluster, no secrets).",
           ".claude/skills/: fixed procedures for cluster runs and validation.",
           "docs/AI_USAGE.md: what it did, where checks caught its mistakes.",
           "Every paid step approved by me; I ran the cloud commands."]), { size: 13 });

pres.writeFile({ fileName: OUT }).then(async () => {
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
});
