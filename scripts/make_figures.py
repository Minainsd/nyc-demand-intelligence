"""
EDA figures for the Week 8 check-in. Inputs are the small summary tables computed ON DATAPROC
(data/out/dataproc/summaries, run_report.json); plotting itself is local.
"""
import glob
import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "data/out/dataproc/summaries"
FIG = ROOT / "figures"
FIG.mkdir(exist_ok=True)

# Validated categorical pair (dataviz reference palette, slots 1-2; CVD dE 24.7). Fixed per entity.
COL = {"fhvhv": "#2a78d6", "yellow": "#eb6834"}
NAME = {"fhvhv": "HVFHV (Uber/Lyft)", "yellow": "Yellow taxi"}
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"

plt.rcParams.update({
    "font.family": "Helvetica Neue", "font.size": 12, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF, "lines.linewidth": 2,
})


def read(name):
    return pd.concat(pd.read_csv(f) for f in glob.glob(str(S / name / "part-*.csv")))


def save(fig, name):
    fig.savefig(FIG / name, dpi=200, bbox_inches="tight")
    plt.close(fig)


# 1. Hour-of-day shape: share of the day's pickups, weekday vs weekend (small multiples, one y-axis)
hp = read("hourly_profile")
hp["share"] = hp.pickups / hp.groupby(["service", "is_weekend"]).pickups.transform("sum") * 100
fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), sharey=True)
for ax, wk in zip(axes, [False, True]):
    for s in ["fhvhv", "yellow"]:
        d = hp[(hp.service == s) & (hp.is_weekend == wk)].sort_values("hour_of_day")
        ax.plot(d.hour_of_day, d.share, color=COL[s])
        if wk:  # direct labels on the right panel only (left ones would collide with the next panel)
            ax.annotate(NAME[s], (d.hour_of_day.iloc[-1], d.share.iloc[-1]), xytext=(6, 0),
                        textcoords="offset points", va="center", color=INK2, fontsize=11)
    ax.set_title("Weekend" if wk else "Weekday", loc="left", color=INK, fontsize=13)
    ax.set_xticks(range(0, 24, 3)); ax.set_xlim(0, 23); ax.set_xlabel("Hour of day")
axes[0].set_ylabel("Share of day's pickups (%)")
fig.suptitle("Taxis peak at evening rush; ride-hail stays busy late into the night",
             x=0.06, y=1.06, ha="left", fontsize=15, color=INK)
fig.legend([plt.Line2D([], [], color=COL[s]) for s in COL], [NAME[s] for s in COL],
           loc="upper right", bbox_to_anchor=(0.98, 1.07), frameon=False, ncol=2)
save(fig, "fig1_hourly_profile.png")

# 2. Daily totals through 2024
dt = read("daily_totals")
dt["day"] = pd.to_datetime(dt.day)
fig, ax = plt.subplots(figsize=(12, 4.2))
for s in ["fhvhv", "yellow"]:
    d = dt[dt.service == s].sort_values("day")
    ax.plot(d.day, d.pickups / 1e3, color=COL[s], linewidth=1.5)
    ax.annotate(NAME[s], (d.day.iloc[-1], d.pickups.iloc[-7:].mean() / 1e3), xytext=(6, 0),
                textcoords="offset points", va="center", color=INK2, fontsize=11)
ax.set_ylabel("Pickups per day (thousands)"); ax.set_ylim(bottom=0)
ax.set_title("HVFHV moves about 6x as many riders a day as yellow taxis (2024)",
             loc="left", fontsize=15, color=INK)
fig.legend([plt.Line2D([], [], color=COL[s]) for s in COL], [NAME[s] for s in COL],
           loc="upper right", frameon=False, ncol=2)
save(fig, "fig2_daily_totals.png")

# 3. Top-10 zones per service (two panels, each its own service color)
zt = read("zone_totals")
fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
for ax, s in zip(axes, ["yellow", "fhvhv"]):
    d = zt[zt.service == s].copy()
    d["share"] = d.pickups / d.pickups.sum() * 100
    d = d.nlargest(10, "pickups").iloc[::-1]
    ax.barh(d.zone_name + " (" + d.borough.str[:3] + ")", d.share, color=COL[s], height=0.7)
    for y, v in enumerate(d.share):
        ax.text(v + 0.1, y, f"{v:.1f}%", va="center", color=INK2, fontsize=10)
    ax.set_title(f"{NAME[s]}: top 10 zones hold {d.share.sum():.0f}% of pickups",
                 loc="left", fontsize=13, color=INK)
    ax.set_xlabel("Share of service's 2024 pickups (%)"); ax.grid(axis="y", visible=False)
fig.tight_layout()
save(fig, "fig3_top_zones.png")

# 4. Naive-baseline error, normalized by mean demand so the two services are comparable
rep = json.loads((ROOT / "data/out/dataproc/run_report.json").read_text().split("RUN_REPORT ", 1)[1])
mae = pd.DataFrame(rep["baseline_mae"])
labels = {"mae_last_hour": "Last hour", "mae_same_hour_yesterday": "Same hour yesterday",
          "mae_same_hour_last_week": "Same hour last week"}
fig, ax = plt.subplots(figsize=(9, 4))
w = 0.38
for i, s in enumerate(["fhvhv", "yellow"]):
    r = mae[mae.service == s].iloc[0]
    vals = [r[k] / r.mean_actual * 100 for k in labels]
    xs = [x + (i - 0.5) * (w + 0.02) for x in range(3)]
    ax.bar(xs, vals, width=w, color=COL[s], label=NAME[s])
    for x, v in zip(xs, vals):
        ax.text(x, v + 0.8, f"{v:.0f}%", ha="center", color=INK2, fontsize=10)
ax.set_xticks(range(3)); ax.set_xticklabels(labels.values()); ax.grid(axis="x", visible=False)
ax.set_ylabel("MAE as % of mean pickups"); ax.set_ylim(0, 45)
ax.legend(frameon=False, loc="upper left", ncol=2)
ax.set_title("Baselines to beat (holdout: Dec 2024, zone x hour)", loc="left", fontsize=14, color=INK)
save(fig, "fig4_baselines.png")
print("figures written:", sorted(p.name for p in FIG.glob("*.png")))
