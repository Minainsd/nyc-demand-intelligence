// Week 8 check-in deck. Numbers come from deck_data.json (built by prep_data.py from the Dataproc run).
// Run: NODE_PATH=<dir with pptxgenjs> node build_deck.js
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");

const D = JSON.parse(fs.readFileSync(path.join(__dirname, "deck_data.json"), "utf8"));
const OUT = path.join(__dirname, "Week8_Checkin_ZifeiQu.pptx");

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
// hex copies for chart options that only accept hex
const HX = { blue: "2A78D6", orange: "EB6834", grid: "E4E3DF", ink2: "52514E", navy: "1C3144", lt2: "F1F3F5" };

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "NYC Urban Mobility Demand Intelligence — Week 8 check-in";
pres.author = "Zifei Qu";
const C = pres.SchemeColor;
const W = 13.333;

// ---------------- layouts ----------------
pres.defineSlideMaster({
  title: "TITLE_DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.5, w: 11.7, h: 1.6, fontSize: 44,
        bold: true, color: C.background1, valign: "bottom", align: "left", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.2, w: 11.7, h: 0.8, fontSize: 22,
        color: C.accent5, margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 1.2, y: 0.4, w: 11.5, h: 0.75, fontSize: 32,
        bold: true, color: C.text2, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "ADSP 32030  ·  Week 8 check-in  ·  Zifei Qu", options: { x: 0.6, y: 7.0, w: 6, h: 0.3,
        fontSize: 10, color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 12.3, y: 7.0, w: 0.5, h: 0.3, fontSize: 10, color: C.accent4, align: "right" },
});

// ---------------- helpers ----------------
const fmt = (n) => n.toLocaleString("en-US");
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
function pill(s, x, y, done, w = 0.8) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h: 0.3, rectRadius: 0.15,
    fill: { color: done ? C.accent3 : C.accent4 }, objectName: done ? "status done" : "status next" });
  s.addText(done ? "DONE" : "NEXT", { x, y, w, h: 0.3, align: "center", valign: "middle", fontSize: 11, bold: true,
    color: C.background1, margin: 0, isTextBox: true });
}
function card(s, x, y, w, h, head, body, opts = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: opts.fill || C.background2 },
    line: opts.dashed ? { color: C.accent4, width: 1.25, dashType: "dash" } : undefined, objectName: "card " + head });
  s.addText(head, { x: x + 0.25, y: y + 0.2, w: w - 0.5, h: 0.45, fontSize: 17, bold: true, color: C.text2,
    fontFace: THEME.headFontFace, margin: 0, valign: "top", isTextBox: true });
  s.addText(body, { x: x + 0.25, y: y + 0.7, w: w - 0.5, h: h - 0.85, fontSize: 14, color: C.text1, margin: 0,
    valign: "top", paraSpaceAfter: 4, isTextBox: true });
}
function stat(s, x, y, w, big, label, dark) {
  s.addText(big, { x, y, w, h: 0.85, fontSize: 40, bold: true, fontFace: THEME.headFontFace,
    color: dark ? C.background1 : C.text2, margin: 0, isTextBox: true });
  s.addText(label, { x, y: y + 0.85, w, h: 0.5, fontSize: 14, color: dark ? C.accent5 : C.accent6, margin: 0,
    valign: "top", isTextBox: true });
}
const bullets = (items, o = {}) => items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, ...o } }));
const chartText = { catAxisLabelColor: HX.ink2, valAxisLabelColor: HX.ink2, catAxisLabelFontFace: "+mn-lt",
  valAxisLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt", catAxisLabelFontSize: 11,
  valAxisLabelFontSize: 11, legendFontSize: 12, titleColor: "14202B", titleFontSize: 14,
  valGridLine: { color: HX.grid, size: 0.75 }, catGridLine: { style: "none" }, catAxisLineShow: true,
  valAxisLineShow: false, catAxisLineColor: "D9DEE3" };

const rep = D.report, q = rep.quality;
const raw = (svc) => q.filter((r) => r.service === svc).reduce((a, r) => a + r.count, 0);
const qc = (svc, reason) => (q.find((r) => r.service === svc && r.reason === reason) || { count: 0 }).count;
const mae = Object.fromEntries(rep.baseline_mae.map((r) => [r.service, r]));
const gb = (b) => (b / 1e9).toFixed(2) + " GB";
const totalClean = D.totals.fhvhv + D.totals.yellow;
const hvShare = (100 * D.totals.fhvhv / totalClean).toFixed(0);
const minutes = (rep.counts.runtime_sec / 60).toFixed(1);

// ================= 1. Title =================
pres.addSection({ title: "Overview" });
let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Overview" });
s.addText("NYC Urban Mobility Demand Intelligence", { placeholder: "title" });
s.addText("Week 8 check-in: forecasting next-hour pickups by NYC taxi zone", { placeholder: "body" });
stat(s, 0.8, 4.6, 3.6, (rep.counts.raw_rows / 1e6).toFixed(1) + "M", "2024 trips processed on Dataproc", true);
stat(s, 4.8, 4.6, 3.6, (rep.counts.zone_hour_rows / 1e6).toFixed(2) + "M", "zone-hour rows, zero-filled", true);
stat(s, 8.8, 4.6, 3.6, minutes + " min", "end-to-end Spark job, 3 workers", true);
s.addText("Zifei Qu  ·  ADSP 32030 Scalable Data Systems  ·  November 17, 2026", { x: 0.8, y: 6.6, w: 11.7, h: 0.4,
  fontSize: 14, color: C.accent5, margin: 0, isTextBox: true });
s.addNotes("One-line pitch: from 280 million raw trips to a clean zone-by-hour demand table that a forecasting model can learn from. Everything on the numbers slides was produced on the course Dataproc cluster.");

// ================= 2. Problem + status =================
s = content("Overview", null, "The question, and where the project stands");
s.addText([
  { text: "Question", options: { bold: true, fontSize: 16, color: C.accent4, breakLine: true } },
  { text: "Can historical NYC taxi and ride-hail trip records forecast next-hour pickups by taxi zone and flag emerging demand hotspots?",
    options: { fontSize: 20, color: C.text2, fontFace: THEME.headFontFace, breakLine: true } },
  { text: " ", options: { fontSize: 10, breakLine: true } },
  { text: "Users", options: { bold: true, fontSize: 16, color: C.accent4, breakLine: true } },
  { text: "Fleet and transportation planners. Results inform planning; they do not claim to optimize dispatch or profit.",
    options: { fontSize: 16, color: C.text1 } },
], { x: 0.6, y: 1.6, w: 5.6, h: 4.6, valign: "top", margin: 0, isTextBox: true });
const status = [
  [true, "Data model", "raw → silver → gold, grain and key per table"],
  [true, "Pipeline on Dataproc", "all of 2024: ingest, clean, aggregate, features"],
  [true, "EDA and first result", "demand patterns + three naive baselines"],
  [true, "Validation", "hand-checked fixture, pandas cross-check, combiner test"],
  [false, "Forecast model", "Spark MLlib on lag + calendar features"],
  [false, "Serving layer", "MongoDB Atlas + Atlas Search + MCP, Streamlit"],
];
status.forEach(([done, head, sub], i) => {
  const y = 1.6 + i * 0.82;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 6.8, y, w: 5.95, h: 0.68, rectRadius: 0.08, fill: { color: C.background2 },
    objectName: "status row " + head });
  pill(s, 7.0, y + 0.19, done);
  s.addText([{ text: head, options: { bold: true, fontSize: 15, color: C.text2, breakLine: true } },
             { text: sub, options: { fontSize: 12, color: C.accent6 } }],
    { x: 8.0, y: y + 0.04, w: 4.6, h: 0.6, valign: "middle", margin: 0, isTextBox: true });
});

// ================= 3. Data model: layers =================
pres.addSection({ title: "1 · Data model" });
s = content("1 · Data model", 1, "Data model: four layers, one grain per table");
const layers = [
  ["RAW · GCS", "TLC monthly Parquet", ["24 files (12 yellow + 12 HVFHV)", gb(D.sizes.raw), "sizes match the TLC source; never modified"], false],
  ["SILVER · Parquet", "trips_clean", ["1 row = 1 cleaned trip", fmt(rep.counts.clean_rows) + " rows", gb(D.sizes.silver) + ", partitioned by service, month"], false],
  ["GOLD · Parquet", "zone_hour_demand\nfeatures_zone_hour", ["1 row = service × zone × hour", fmt(rep.counts.zone_hour_rows) + " rows", gb(D.sizes.gold) + " (≈50× smaller than raw)"], false],
  ["SERVING · MongoDB", "zones · zone_daily\nforecasts", ["compact summaries + predictions", "Atlas Search on zone names", "read-only MCP for Claude"], true],
];
const bw = 2.7, gap = 0.45;
layers.forEach(([tag, name, lines, planned], i) => {
  const x = 0.6 + i * (bw + gap), y = 1.55, h = 3.35;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: bw, h, rectRadius: 0.08,
    fill: { color: planned ? C.background1 : C.background2 },
    line: planned ? { color: C.accent4, width: 1.25, dashType: "dash" } : undefined, objectName: "layer " + tag });
  s.addText(tag, { x: x + 0.2, y: y + 0.18, w: bw - 0.4, h: 0.3, fontSize: 11, bold: true, color: C.accent4, margin: 0,
    charSpacing: 1, isTextBox: true });
  s.addText(name, { x: x + 0.2, y: y + 0.5, w: bw - 0.4, h: 0.8, fontSize: 16, bold: true, color: C.text2,
    fontFace: THEME.headFontFace, margin: 0, valign: "top", isTextBox: true });
  s.addText(bullets(lines, { fontSize: 13, color: C.text1, paraSpaceAfter: 6 }), { x: x + 0.2, y: y + 1.4, w: bw - 0.4,
    h: 1.85, margin: 0, valign: "top", isTextBox: true });
  pill(s, x + 0.2, y + h - 0.0 + 0.15, !planned);
  if (i < 3) s.addShape(pres.shapes.LINE, { x: x + bw + 0.06, y: y + h / 2, w: gap - 0.12, h: 0,
    line: { color: C.accent4, width: 2, endArrowType: "triangle" }, objectName: "flow arrow" });
});
card(s, 0.6, 5.55, 5.85, 1.25, "dim_zone  ·  key LocationID",
  "263 NYC zones (264/265 excluded). Built in-job from the TLC lookup CSV; not yet saved as its own table.");
card(s, 6.9, 5.55, 5.85, 1.25, "Hour spine  ·  key pickup_hour",
  "All 8,784 hours of 2024, cross-joined with zones. Built in-job; not saved as its own table.");
s.addNotes("Raw is immutable. Silver is trip grain for quality work. Gold is the modelling grain: one row per service, zone and hour. Serving is planned: MongoDB holds only compact summaries and forecasts, not trips.");

// ================= 4. Grain / key table =================
s = content("1 · Data model", 1, "Every table has a grain, a key, and a job");
const hdr = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: HX.navy }, fontSize: 13 } });
const row = (cells, planned) => cells.map((t, i) => ({ text: t, options: { fontSize: 12.5, color: planned ? "5F6B76" : "14202B",
  bold: i === 0, italic: planned && i === 0, fill: { color: i === 0 ? HX.lt2 : "FFFFFF" } } }));
s.addTable([
  [hdr("Table"), hdr("Grain (one row =)"), hdr("Key"), hdr("What it answers")],
  row(["trips_clean", "one cleaned trip", "none natural; partitioned by service, src_month", "data quality, trip-level stats, re-aggregation"]),
  row(["dim_zone", "one taxi zone (built in-job, not persisted yet)", "LocationID (1–263)", "zone / borough names; Atlas Search lookup"]),
  row(["zone_hour_demand", "service × zone × hour, zero-filled", "(service, pu_zone, pickup_hour)", "how many pickups? — the forecast target"]),
  row(["features_zone_hour", "same as above", "same as above", "lag_1h, lag_24h, lag_168h, roll_mean_24h → model inputs"]),
  row(["forecasts (next)", "zone × target hour × model", "(pu_zone, target_hour, model_version)", "predicted vs actual; hotspot flags"], true),
  row(["zone_daily (Mongo, next)", "zone × day, 24 hourly counts embedded", "_id = zone_id + date", "dashboard reads one document per zone-day"], true),
], { x: 0.6, y: 1.55, w: 12.13, colW: [2.55, 2.95, 3.28, 3.35], border: { type: "solid", pt: 0.75, color: "D9DEE3" },
  margin: [0.06, 0.1, 0.06, 0.1], rowH: 0.62, valign: "middle" });
s.addText("Grey rows are designed but not built yet.", { x: 0.6, y: 6.5, w: 8, h: 0.35, fontSize: 12, italic: true,
  color: C.accent4, margin: 0, isTextBox: true });

// ================= 5. Why sufficient =================
s = content("1 · Data model", 1, "Why this model is proper and sufficient");
const g = rep.counts.grid_expected;
card(s, 0.6, 1.55, 5.9, 2.45, "Zero-filled grid",
  bullets([`Hours with no pickups are rows with 0, not missing rows.`,
           `So lag_1h / lag_24h / lag_168h shift by exact hours.`,
           `Check: 2 services × 263 zones × 8,784 h = ${fmt(g)} rows = gold row count.`]));
card(s, 6.85, 1.55, 5.9, 2.45, "Shuffle key = (service, zone, hour)",
  bullets([`Spark aggregates map-side first (the combiner), so partial counts cross the shuffle — not ${(rep.counts.clean_rows / 1e6).toFixed(0)}M trips.`,
           `Checked identical with and without a combiner (local test, Jan 2024 yellow).`]));
card(s, 0.6, 4.3, 5.9, 2.45, "Time handled deliberately",
  bullets([`TLC timestamps are NYC wall-clock; Spark session runs in UTC.`,
           `No DST gaps or duplicated hours in the hour spine.`,
           `Pickups outside the file's month are rejected (stray dates).`]));
card(s, 6.85, 4.3, 5.9, 2.45, "Answers both parts of the question",
  bullets([`Forecast: next-hour pickups = f(lags, hour, weekday, holiday) on the gold grain.`,
           `Hotspot: actual or forecast above the zone's usual same-hour level (e.g. > mean + 2σ).`]));

// ================= 6. Pipeline built =================
pres.addSection({ title: "2 · What is built" });
s = content("2 · What is built", 2, "What is built: a batch pipeline on Dataproc");
const steps = [
  [true, "Ingest", `Spark job: 24 downloads in parallel, TLC → GCS (${gb(D.sizes.raw)})`],
  [true, "Clean", "map 2 schemas onto 1; 5 reject rules, counted per reason"],
  [true, "Aggregate", "group by (service, zone, hour); left-join onto full grid"],
  [true, "Features", "window lags 1 h / 24 h / 168 h; 24 h rolling mean"],
  [true, "Baselines", "MAE of 3 naive forecasts on Dec 2024 holdout"],
  [false, "Model", "Spark MLlib regressor vs baselines"],
  [false, "Serve", "MongoDB Atlas, Atlas Search, MCP, Streamlit"],
];
steps.forEach(([done, head, sub], i) => {
  const y = 1.5 + i * 0.66;
  s.addShape(pres.shapes.OVAL, { x: 0.6, y: y + 0.08, w: 0.42, h: 0.42, fill: { color: done ? C.text2 : C.background1 },
    line: done ? undefined : { color: C.accent4, width: 1.25, dashType: "dash" }, objectName: "step " + head });
  s.addText(String(i + 1), { x: 0.6, y: y + 0.08, w: 0.42, h: 0.42, align: "center", valign: "middle", fontSize: 13,
    bold: true, color: done ? C.background1 : C.accent4, margin: 0, isTextBox: true });
  s.addText([{ text: head + "   ", options: { bold: true, color: C.text2, fontSize: 15 } },
             { text: sub, options: { color: done ? C.text1 : C.accent4, fontSize: 14 } }],
    { x: 1.2, y, w: 6.2, h: 0.58, valign: "middle", margin: 0, isTextBox: true });
});
s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 7.75, y: 1.5, w: 5.0, h: 5.25, rectRadius: 0.08, fill: { color: C.text2 },
  objectName: "run evidence" });
s.addText("2024 run on Dataproc", { x: 8.05, y: 1.7, w: 4.4, h: 0.4, fontSize: 17, bold: true, color: C.background1,
  fontFace: THEME.headFontFace, margin: 0, isTextBox: true });
[[fmt(rep.counts.raw_rows), "raw trips read"], [fmt(rep.counts.clean_rows), "trips kept after cleaning"],
 [fmt(rep.counts.zone_hour_rows), "zone-hour rows written"], [minutes + " min", "build job wall-clock"]].forEach(([b, l], i) => {
  s.addText([{ text: b, options: { fontSize: 26, bold: true, color: C.background1, fontFace: THEME.headFontFace, breakLine: true } },
             { text: l, options: { fontSize: 13, color: C.accent5 } }],
    { x: 8.05, y: 2.25 + i * 0.86, w: 4.4, h: 0.8, margin: 0, valign: "top", isTextBox: true });
});
s.addText("Dataproc 2.2 · Spark 3.5 · 1 master + 3 × n2-standard-4 · GCS · Parquet · pytest", { x: 8.05, y: 5.85, w: 4.4,
  h: 0.7, fontSize: 12, color: C.accent5, margin: 0, valign: "top", isTextBox: true });

// ================= 7. Validation =================
s = content("2 · What is built", 2, "Checked before trusting it");
const L = D.local;
card(s, 0.6, 1.55, 5.9, 3.3, "Local tests  (Mac, Spark local mode)",
  bullets([`12-trip hand-checked fixture: every reject rule, an hour boundary, a zero-filled hour, a 168 h lag — 5 / 5 tests pass.`,
           `Jan 2024 yellow (${fmt(L.pandas_raw_rows)} trips): Spark gold vs an independent pandas implementation — ${fmt(L.cells_compared)} zone-hour cells, ${L.cells_mismatched} mismatches.`,
           `With vs without combiner (reduceByKey vs groupByKey): identical ${fmt(L.combiner_keys)} keys, total ${fmt(L.combiner_total)} both ways.`]));
card(s, 6.85, 1.55, 5.9, 3.3, "Actual Dataproc run  (cluster, 2024)",
  bullets([`All 24 files copied; GCS sizes equal the TLC source sizes.`,
           `Raw rows − rejected rows = clean rows, per service (next slide).`,
           `Gold row count = expected grid exactly: ${fmt(g)}.`,
           `Totals preserved: sum of zone-hour pickups = ${fmt(totalClean)} = clean trips.`]), { fill: C.background2 });
stat(s, 0.6, 5.2, 2.8, "5 / 5", "hand-checked tests pass (local)");
stat(s, 3.55, 5.2, 2.8, String(L.cells_mismatched), `mismatches in ${fmt(L.cells_compared)} cells vs pandas (local)`);
stat(s, 6.85, 5.2, 2.8, "0 of 24", "file-size mismatches vs TLC (Dataproc)");
stat(s, 9.8, 5.2, 2.95, "= grid", "gold rows equal 2 × 263 × 8,784 (Dataproc)");

// ================= 8. Data quality =================
pres.addSection({ title: "3 · What the data shows" });
s = content("3 · What the data shows", 3, "Data quality: 99.93% of trips kept");
const yr = raw("yellow"), hr = raw("fhvhv");
const pct = (n, d) => (100 * n / d).toFixed(2) + "%";
const qrow = (label, y, h, bold) => [label, fmt(y), fmt(h)].map((t, i) => ({ text: t, options: { fontSize: 14, bold: !!bold,
  align: i ? "right" : "left", color: "14202B", fill: { color: bold ? HX.lt2 : "FFFFFF" } } }));
s.addTable([
  [hdr("Reject reason (first rule that fails)"), { ...hdr("Yellow"), options: { ...hdr("").options, align: "right" } },
   { ...hdr("HVFHV"), options: { ...hdr("").options, align: "right" } }],
  qrow("Raw trips", yr, hr, true),
  qrow("Pickup zone unknown (264/265)", qc("yellow", "pickup_zone_unknown"), qc("fhvhv", "pickup_zone_unknown")),
  qrow("Duration ≤ 0 or > 6 h", qc("yellow", "bad_duration"), qc("fhvhv", "bad_duration")),
  qrow("Distance < 0 or > 200 mi", qc("yellow", "bad_distance"), qc("fhvhv", "bad_distance")),
  qrow("Pickup outside the file's month", qc("yellow", "pickup_outside_file_month"), qc("fhvhv", "pickup_outside_file_month")),
  qrow("Kept", qc("yellow", "kept"), qc("fhvhv", "kept"), true),
], { x: 0.6, y: 1.55, w: 7.6, colW: [3.8, 1.9, 1.9], border: { type: "solid", pt: 0.75, color: "D9DEE3" },
  margin: [0.06, 0.12, 0.06, 0.12], rowH: 0.55, valign: "middle" });
stat(s, 8.8, 1.6, 3.9, pct(qc("yellow", "kept"), yr), "of yellow trips kept — losses are mostly unknown pickup zones");
stat(s, 8.8, 3.3, 3.9, pct(qc("fhvhv", "kept"), hr), "of HVFHV trips kept — the ride-hail feed is very clean");
s.addText("Pickups are completed trips, not total demand: unmet requests are not in the data.", { x: 8.8, y: 5.1, w: 3.95,
  h: 1.0, fontSize: 14, italic: true, color: C.accent6, margin: 0, valign: "top", isTextBox: true });

// ================= 9. Weekly volume =================
s = content("3 · What the data shows", 3, `Ride-hail carries ${hvShare}% of trips, steadily all year`);
s.addChart(pres.charts.LINE, [
  { name: "HVFHV (Uber/Lyft)", labels: D.weekly.labels, values: D.weekly.fhvhv },
  { name: "Yellow taxi", labels: D.weekly.labels, values: D.weekly.yellow },
], { x: 0.6, y: 1.5, w: 8.6, h: 5.3, ...chartText, chartColors: [HX.blue, HX.orange], lineSize: 2, lineDataSymbol: "none",
  showLegend: true, legendPos: "t", showTitle: true, title: "Average pickups per day, by week of 2024 (thousands)",
  catAxisLabelFrequency: 4, valAxisMinVal: 0 });
stat(s, 9.7, 1.7, 3.0, (D.totals.fhvhv / 1e6).toFixed(1) + "M", "HVFHV trips in 2024");
stat(s, 9.7, 3.3, 3.0, (D.totals.yellow / 1e6).toFixed(1) + "M", "yellow taxi trips in 2024");
s.addText("Dips: New Year, July 4th week, late August, Thanksgiving (yellow) and Christmas week — holidays will need their own features.",
  { x: 9.7, y: 4.9, w: 3.05, h: 1.8, fontSize: 14, color: C.accent6, margin: 0, valign: "top", isTextBox: true });

// ================= 10. Hourly rhythm =================
s = content("3 · What the data shows", 3, "Two services, two daily rhythms");
const hours = Array.from({ length: 24 }, (_, h) => String(h));
const H = D.hourly;
const peak = (a) => a.indexOf(Math.max(...a));
[["Weekday", "wd", 0.6], ["Weekend", "we", 6.75]].forEach(([t, k, x]) => {
  s.addChart(pres.charts.LINE, [
    { name: "HVFHV (Uber/Lyft)", labels: hours, values: H["fhvhv_" + k] },
    { name: "Yellow taxi", labels: hours, values: H["yellow_" + k] },
  ], { x, y: 1.5, w: 5.95, h: 4.05, ...chartText, chartColors: [HX.blue, HX.orange], lineSize: 2, lineDataSymbol: "none",
    showLegend: true, legendPos: "t", showTitle: true, title: `${t}: share of the day's pickups by hour (%)`,
    catAxisLabelFrequency: 3, valAxisMinVal: 0, valAxisMaxVal: 8 });
});
const fmtH = (h) => (h % 12 || 12) + (h < 12 ? " AM" : " PM");
s.addText(bullets([
  `Weekday: HVFHV has a morning commute peak at ${fmtH(peak(H.fhvhv_wd.slice(0, 12)))} (${Math.max(...H.fhvhv_wd.slice(0, 12)).toFixed(1)}% of the day); yellow peaks at ${fmtH(peak(H.yellow_wd))} (${Math.max(...H.yellow_wd).toFixed(1)}%).`,
  `Weekend: both run late; HVFHV still has ${H.fhvhv_we[0].toFixed(1)}% of the day's pickups at midnight. Hour × weekday must be model features.`,
], { fontSize: 14, color: C.text1, paraSpaceAfter: 6 }), { x: 0.6, y: 5.7, w: 12.1, h: 1.15, margin: 0, valign: "top", isTextBox: true });

// ================= 11. Top zones =================
s = content("3 · What the data shows", 3, "Yellow taxis are concentrated; ride-hail is spread out");
[["yellow", "Yellow taxi", HX.orange, 0.6], ["fhvhv", "HVFHV (Uber/Lyft)", HX.blue, 6.75]].forEach(([k, name, col, x]) => {
  const T = D["top_" + k];
  s.addChart(pres.charts.BAR, [{ name, labels: [...T.labels].reverse(), values: [...T.share].reverse() }], {
    x, y: 1.5, w: 5.95, h: 5.3, barDir: "bar", ...chartText, chartColors: [col], showLegend: false, showTitle: true,
    title: `${name}: top 10 zones = ${T.top10.toFixed(0)}% of pickups`, showValue: true, dataLabelPosition: "outEnd",
    dataLabelFormatCode: '0.0"%"', dataLabelColor: HX.ink2, dataLabelFontSize: 11, dataLabelFontFace: "+mn-lt",
    valAxisHidden: true, valGridLine: { style: "none" }, barGapWidthPct: 45, catAxisLabelFontSize: 11 });
});

// ================= 12. Baselines =================
s = content("3 · What the data shows", 3, "First result: the baselines a model must beat");
const bl = [["mae_last_hour", "Last hour"], ["mae_same_hour_yesterday", "Same hour yesterday"], ["mae_same_hour_last_week", "Same hour last week"]];
s.addChart(pres.charts.BAR, ["fhvhv", "yellow"].map((k) => ({
  name: k === "fhvhv" ? "HVFHV (Uber/Lyft)" : "Yellow taxi", labels: bl.map((b) => b[1]),
  values: bl.map((b) => +(100 * mae[k][b[0]] / mae[k].mean_actual).toFixed(1)) })), {
  x: 0.6, y: 1.5, w: 7.4, h: 5.3, barDir: "col", barGrouping: "clustered", ...chartText, chartColors: [HX.blue, HX.orange],
  showLegend: true, legendPos: "t", showTitle: true, title: "MAE as % of mean pickups — holdout Dec 2024, every zone-hour",
  showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: '0"%"', dataLabelColor: HX.ink2, dataLabelFontSize: 12,
  dataLabelFontFace: "+mn-lt", valAxisMinVal: 0, valAxisMaxVal: 40, barGapWidthPct: 60 });
const mrow = (cells, b) => cells.map((t, i) => ({ text: t, options: { fontSize: 13, bold: !!b, align: i ? "right" : "left",
  color: "14202B", fill: { color: b ? HX.lt2 : "FFFFFF" } } }));
s.addTable([
  mrow(["MAE (pickups / zone-hour)", "HVFHV", "Yellow"], true),
  mrow(["Mean actual", mae.fhvhv.mean_actual.toFixed(1), mae.yellow.mean_actual.toFixed(1)]),
  ...bl.map(([k, l]) => mrow([l, mae.fhvhv[k].toFixed(1), mae.yellow[k].toFixed(1)])),
], { x: 8.4, y: 1.6, w: 4.35, colW: [2.35, 1.0, 1.0], border: { type: "solid", pt: 0.75, color: "D9DEE3" },
  margin: [0.05, 0.1, 0.05, 0.1], rowH: 0.42 });
s.addText(bullets([
  "Last hour wins in December for both services.",
  "In January (local run, yellow only) same-hour-last-week was best: 3.3 vs 4.3. Holiday weeks break the weekly pattern — the model needs calendar and holiday features.",
], { fontSize: 14, color: C.text1, paraSpaceAfter: 6 }), { x: 8.4, y: 3.95, w: 4.35, h: 2.85, margin: 0, valign: "top", isTextBox: true });

// ================= 13. Not working yet =================
pres.addSection({ title: "4 · Gaps and plan" });
s = content("4 · Gaps and plan", 4, "What is not working yet");
const gaps = [
  ["Only 2024 is processed", "2023–2025 is ≈19 GB raw; not yet run at that scale.", "same job with --year 2023 / 2025 on the cluster."],
  ["Holidays break seasonality", "Same-hour-last-week error jumps in December.", "add a US holiday calendar and day-before / day-after flags."],
  ["Pickups ≠ demand", "Only completed trips are recorded; unmet requests are invisible.", "state it as a limit; test HVFHV request → on-scene wait as a pressure signal."],
  ["Big-data evidence is thin", "No single-node comparison or memory numbers yet.", "run the job on 1 node vs 3 workers; record Spark UI shuffle and memory."],
];
gaps.forEach(([h, prob, fix], i) => card(s, 0.6 + (i % 2) * 6.25, 1.55 + Math.floor(i / 2) * 2.65, 5.9, 2.4, h, [
  { text: prob, options: { breakLine: true } },
  { text: " ", options: { fontSize: 6, breakLine: true } },
  { text: "Fix → ", options: { bold: true, color: C.accent3 } }, { text: fix }]));

// ================= 14. Plan =================
s = content("4 · Gaps and plan", 4, "Plan to December 11");
const plan = [
  ["Nov 17 – 24", "Scale up", "Run 2023–2025 on Dataproc; single-node vs cluster timing; Spark UI shuffle evidence."],
  ["Nov 24 – Dec 1", "Model", "MLlib gradient-boosted trees on lags + hour + weekday + holiday; train 2023–24, test 2025 vs baselines. (Thanksgiving week: lighter.)"],
  ["Dec 1 – 6", "Serve", "Load zones, zone_daily, forecasts into MongoDB Atlas; Atlas Search on zone names; Spark SQL vs Mongo aggregation cross-check; read-only MCP."],
  ["Dec 6 – 11", "Show", "Streamlit dashboard with forecasts and hotspots; final report and slides."],
];
s.addShape(pres.shapes.LINE, { x: 0.85, y: 2.45, w: 11.65, h: 0, line: { color: C.accent5, width: 2 }, objectName: "timeline" });
plan.forEach(([when, head, body], i) => {
  const x = 0.6 + i * 3.1;
  s.addShape(pres.shapes.OVAL, { x: x + 0.1, y: 2.25, w: 0.4, h: 0.4, fill: { color: C.text2 }, objectName: "milestone " + head });
  s.addText(when, { x, y: 2.85, w: 2.9, h: 0.35, fontSize: 13, bold: true, color: C.accent4, margin: 0, isTextBox: true });
  card(s, x, 3.3, 2.85, 2.9, head, body);
});

// ---------------- write + theme ----------------
pres.writeFile({ fileName: OUT }).then(async () => {
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
});
