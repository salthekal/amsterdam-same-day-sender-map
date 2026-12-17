"""Launch map, coverage curve and interactive map for the hub plan."""
import json
from pathlib import Path

import h3
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "hubs"
BG, INK, MUTED, ACC, HOT = "#0B1020", "#E8ECF5", "#8A93A8", "#2DE1C2", "#FF5A5F"
ZONE = ["#2DE1C2", "#FFB347", "#7AA2FF", "#FF5A5F", "#C792EA", "#9BE564"]

u = pd.read_csv(OUT / "hexes.csv")
hubs = pd.read_csv(OUT / "hubs.csv")
cov = pd.read_csv(OUT / "coverage_by_p.csv")
s = json.loads((OUT / "summary.json").read_text())
lat0 = np.radians(52.37)


def xy(lat, lon):
    return np.asarray(lon) * np.cos(lat0), np.asarray(lat)


def polys(cells):
    out = []
    for c in cells:
        b = np.array(h3.cell_to_boundary(c))
        x, y = xy(b[:, 0], b[:, 1])
        out.append(np.c_[x, y])
    return out


def launch_map(path):
    fig, ax = plt.subplots(figsize=(12, 12), dpi=150)
    fig.patch.set_facecolor(BG); ax.set_facecolor(BG); ax.axis("off")
    v = u.smoothed.values; n = (v / v.max()) ** 0.5
    cols = plt.cm.plasma(0.12 + 0.88 * n); cols[:, 3] = 0.15 + 0.85 * n
    ax.add_collection(PolyCollection(polys(u.hex), facecolors=cols, edgecolors="none"))
    CX, CY = xy(hubs.lat.mean(), hubs.lon.mean())
    for h in hubs.itertuples():
        z = u[u.hub == h.hub_id]
        ax.add_collection(PolyCollection(polys(z.hex), facecolors="none", edgecolors=ZONE[h.hub_id - 1],
                                         linewidths=0.6, alpha=0.55))
        x, y = xy(h.lat, h.lon)
        for sz, a in [(2600, .06), (1100, .15), (380, .35)]:
            ax.scatter(x, y, s=sz, color=ZONE[h.hub_id - 1], alpha=a, lw=0, zorder=5)
        ax.scatter(x, y, s=120, color="white", zorder=6, edgecolors=ZONE[h.hub_id - 1], linewidths=2)
        ang = np.arctan2(y - CY, x - CX)
        off = (np.cos(ang) * 150, np.sin(ang) * 120)
        ax.annotate(f"Hub {h.hub_id}  {h.neighbourhood.replace('near ', '')}\n{h.expected_senders:,.0f} expected senders",
                    (x, y), off, textcoords="offset points", color=INK, fontsize=11, weight="bold", zorder=7,
                    ha="left" if off[0] > 0 else "right", va="center",
                    arrowprops=dict(arrowstyle="-", color=ZONE[h.hub_id - 1], lw=1.2))
    x, y = xy(u.lat, u.lon)
    ax.set_xlim(x.min() - .01, x.max() + .01); ax.set_ylim(y.min() - .01, y.max() + .01); ax.set_aspect("equal")
    p = s["launch_size"]; c = s["coverage"][str(p)]
    fig.text(.05, .965, "AMSTERDAM LAUNCH ENGINE", color=ACC, fontsize=14, weight="bold", va="top")
    fig.text(.05, .94, f"{p} courier hubs reach {c['optimised']:.0%} of expected same-day senders within 10 min by bike",
             color=INK, fontsize=17, weight="bold", va="top")
    fig.text(.05, .912, f"Uber H3 res 9 hexes, smoothed demand  ·  maximum coverage optimisation (exact MILP)  ·  "
             f"densest-spot placement reaches {c['greedy_densest']:.0%}", color=MUTED, fontsize=11, va="top")
    fig.text(.05, .03, "Travel time estimated as straight-line distance x 1.3 at 15 km/h. Data: Overture Maps 2026-11. "
             "salmanaboud.com", color=MUTED, fontsize=9)
    plt.savefig(path, facecolor=BG, bbox_inches="tight"); plt.close(fig)


def coverage_curve(path):
    fig, ax = plt.subplots(figsize=(10, 6), dpi=150)
    fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
    ax.fill_between(cov.p, cov.speed_12 * 100, cov.speed_18 * 100, color=ACC, alpha=0.12, label="Bike speed 12 to 18 km/h")
    ax.plot(cov.p, cov.optimised * 100, color=ACC, lw=3.5, marker="o", label="Optimised (MCLP)")
    ax.plot(cov.p, cov.naive_circles * 100, color="#7AA2FF", lw=2, marker="o", label="Optimised on straight-line circles")
    ax.plot(cov.p, cov.greedy_densest * 100, color=HOT, lw=2, marker="o", label="Hubs on the densest hexes")
    for sp in ax.spines.values(): sp.set_color("#26304A")
    ax.tick_params(colors=MUTED); ax.grid(color="#1E2740")
    ax.set_xlabel("Number of hubs", color=INK); ax.set_ylabel("% of expected senders within 10 min", color=INK)
    ax.set_ylim(0, 100); ax.legend(frameon=False, labelcolor=INK, loc="lower right")
    ax.set_title("Where you put the hubs matters more than how many", color=INK, fontsize=14, loc="left")
    plt.savefig(path, facecolor=BG, bbox_inches="tight"); plt.close(fig)


def html_map(path):
    import folium
    m = folium.Map(location=[52.365, 4.9], zoom_start=12, tiles="OpenStreetMap")
    v = u.smoothed.values; mx = v.max()
    for r in u[u.smoothed > 0.3].itertuples():
        b = h3.cell_to_boundary(r.hex)
        col = matplotlib.colors.to_hex(plt.cm.plasma(0.12 + 0.88 * (r.smoothed / mx) ** 0.5))
        folium.Polygon(b, color=col, weight=0, fill=True, fill_opacity=0.15 + 0.7 * (r.smoothed / mx) ** 0.5,
                       tooltip=f"{r.neighbourhood}: {r.smoothed:.1f} expected senders (90%: {r.lo90:.1f} to {r.hi90:.1f})").add_to(m)
    for h in hubs.itertuples():
        folium.CircleMarker([h.lat, h.lon], radius=10, color=ZONE[h.hub_id - 1], fill=True, fill_opacity=1,
                            tooltip=f"Hub {h.hub_id} {h.neighbourhood}: {h.expected_senders:,.0f} expected senders, "
                                    f"median {h.median_min} min").add_to(m)
    m.save(path)


if __name__ == "__main__":
    launch_map(OUT / "launch_map.png"); coverage_curve(OUT / "coverage_curve.png"); html_map(OUT / "launch_map.html")
    print("ok")
