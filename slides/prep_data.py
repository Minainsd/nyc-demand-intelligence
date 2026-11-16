"""Collect slide numbers/series from Dataproc outputs (data/out/dataproc) + local checks into deck_data.json."""
import glob, json
from pathlib import Path
import pandas as pd
R = Path(__file__).resolve().parents[1]; S = R / "data/out/dataproc/summaries"
rd = lambda n: pd.concat(pd.read_csv(f) for f in glob.glob(str(S / n / "part-*.csv")))
rep = json.loads((R / "data/out/dataproc/run_report.json").read_text().split("RUN_REPORT ", 1)[1])
loc = json.loads((R / "data/out/local_checks.json").read_text())
sizes = {l.split()[1].rsplit("/", 1)[1]: int(l.split()[0]) for l in (R / "data/out/dataproc/storage_sizes.txt").read_text().split("\n") if l.strip()}
out = {"report": rep, "local": loc, "sizes": sizes}
hp = rd("hourly_profile"); hp["share"] = hp.pickups / hp.groupby(["service", "is_weekend"]).pickups.transform("sum") * 100
out["hourly"] = {f"{s}_{'we' if w else 'wd'}": hp[(hp.service == s) & (hp.is_weekend == w)].sort_values("hour_of_day").share.round(2).tolist()
                 for s in ["fhvhv", "yellow"] for w in [False, True]}
dt = rd("daily_totals"); dt["day"] = pd.to_datetime(dt.day)
wk = dt.assign(week=dt.day.dt.to_period("W-SUN").dt.start_time).groupby(["service", "week"]).pickups.mean().reset_index()
wk = wk[wk.week >= "2024-01-01"]
out["weekly"] = {"labels": wk[wk.service == "yellow"].week.dt.strftime("%b %d").tolist(),
                 **{s: (wk[wk.service == s].pickups / 1e3).round(1).tolist() for s in ["fhvhv", "yellow"]}}
zt = rd("zone_totals")
for s in ["fhvhv", "yellow"]:
    d = zt[zt.service == s].copy(); d["share"] = d.pickups / d.pickups.sum() * 100
    d = d.nlargest(10, "pickups")
    out[f"top_{s}"] = {"labels": (d.zone_name + " (" + d.borough.str[:3] + ")").tolist(), "share": d.share.round(2).tolist(),
                       "top10": round(d.share.sum(), 1)}
tot = {s: int(zt[zt.service == s].pickups.sum()) for s in ["fhvhv", "yellow"]}
out["totals"] = tot
(Path(__file__).parent / "deck_data.json").write_text(json.dumps(out, indent=1, default=str))
print(json.dumps({k: out[k] for k in ["sizes", "totals"]}), out["top_yellow"]["top10"], out["top_fhvhv"]["top10"], len(out["weekly"]["labels"]))
