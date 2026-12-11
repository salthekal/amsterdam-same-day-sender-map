"""Amsterdam small-business sender map for a same-day courier service.
Inputs: Overture Maps places and division areas (release 2026-11-18.0) for an Amsterdam box,
pulled with get_overture.py. Output: scored places, 500 m grid, district and segment tables, map."""
import sys, json, math
import numpy as np, pandas as pd, pyarrow.parquet as pq
from shapely import wkb
from shapely.geometry import box
from shapely.prepared import prep
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap

places_path, div_path, code_dir, out_dir = sys.argv[1:5]
CELL = 500  # metres
LAT0, LON0 = 52.37, 4.90
KX, KY = 111320*math.cos(math.radians(LAT0)), 110574
to_xy = lambda lon, lat: ((lon-LON0)*KX, (lat-LAT0)*KY)
to_ll = lambda x, y: (x/KX+LON0, y/KY+LAT0)

div = pq.read_table(div_path).to_pandas()
div["nm"] = div.names.apply(lambda n: n["primary"])
city = wkb.loads(div[(div.nm=="Amsterdam")&(div.subtype=="county")].iloc[0].geometry)
P = prep(city)
districts = [(r.nm, wkb.loads(r.geometry)) for r in div[div.subtype=="macrohood"].itertuples()]
hoods = [(r.nm, wkb.loads(r.geometry)) for r in div[div.subtype.isin(["neighborhood","microhood"])].itertuples()]

pl = pq.read_table(places_path).to_pandas()
pl["pt"] = pl.geometry.apply(wkb.loads)
pl = pl[pl.pt.apply(P.contains)].copy()
n_all = len(pl)
pl["cat"] = pl.taxonomy.apply(lambda t: t["primary"] if t is not None else None)
pl["name"] = pl.names.apply(lambda n: n["primary"] if n is not None else None)
pl = pl[~pl.operating_status.isin(["permanently_closed","temporarily_closed"])]
pl = pl[pl.confidence >= 0.5].copy()

score = pd.read_csv(f"{code_dir}/scoring_table.csv")
excl = pd.read_csv(f"{code_dir}/excluded.csv")
pl = pl.merge(score, how="left", left_on="cat", right_on="category").drop(columns="category")
pl["score"] = pl.score.fillna(0.0)
pl["excluded"] = pl.cat.isin(excl.category) | pl.basic_category.isin(excl.category)
pl.loc[pl.excluded & ~pl.cat.isin(score.category), "score"] = 0.0
pl["lon"] = pl.pt.apply(lambda p: p.x); pl["lat"] = pl.pt.apply(lambda p: p.y)
xy = np.array([to_xy(a, b) for a, b in zip(pl.lon, pl.lat)])
pl["gx"] = np.floor(xy[:,0]/CELL).astype(int); pl["gy"] = np.floor(xy[:,1]/CELL).astype(int)

def label(lon, lat):
    from shapely.geometry import Point
    p = Point(lon, lat)
    d = next((n for n, g in districts if g.contains(p)), None)
    hs = [(g.area, n) for n, g in hoods if g.contains(p)]
    if hs: return d, min(hs)[1]
    near = min(((g.distance(p), n) for n, g in hoods), default=(1, None))
    return d, (f"near {near[1]}" if near[0] < 0.006 else None)

# grid over the city
minx, miny, maxx, maxy = city.bounds
x0, y0 = to_xy(minx, miny); x1, y1 = to_xy(maxx, maxy)
cells = []
for gx in range(int(math.floor(x0/CELL)), int(math.ceil(x1/CELL))):
    for gy in range(int(math.floor(y0/CELL)), int(math.ceil(y1/CELL))):
        clon, clat = to_ll((gx+.5)*CELL, (gy+.5)*CELL)
        a = to_ll(gx*CELL, gy*CELL); b = to_ll((gx+1)*CELL, (gy+1)*CELL)
        if city.intersects(box(a[0], a[1], b[0], b[1])):
            cells.append((gx, gy, clon, clat))
grid = pd.DataFrame(cells, columns=["gx","gy","lon","lat"])
agg = pl.groupby(["gx","gy"]).agg(places=("id","size"),
        likely_senders=("score", lambda s: int((s>=0.5).sum())),
        expected_senders=("score","sum")).reset_index()
grid = grid.merge(agg, how="left", on=["gx","gy"]).fillna({"places":0,"likely_senders":0,"expected_senders":0})
grid["per_km2"] = grid.expected_senders/(CELL*CELL/1e6)
lab = grid.apply(lambda r: label(r.lon, r.lat), axis=1)
grid["district"] = [l[0] for l in lab]; grid["neighbourhood"] = [l[1] for l in lab]
topseg = pl[pl.score>0].groupby(["gx","gy","segment"]).score.sum().reset_index().sort_values("score").groupby(["gx","gy"]).tail(1)
grid = grid.merge(topseg[["gx","gy","segment"]].rename(columns={"segment":"top_segment"}), how="left", on=["gx","gy"])
grid = grid.sort_values("expected_senders", ascending=False).reset_index(drop=True)
grid["rank"] = grid.index+1

# headline numbers
tot = grid.expected_senders.sum()
n10 = math.ceil(len(grid)*0.10)
share_top10 = grid.expected_senders.head(n10).sum()/tot
area_share = n10/len(grid)
seg = pl[pl.score>0].groupby("segment").agg(places=("id","size"),
        likely_senders=("score", lambda s: int((s>=0.5).sum())), expected_senders=("score","sum")).sort_values("expected_senders", ascending=False)
top_cells = grid.head(n10)
seg_in_top = pl[pl.score>0].merge(top_cells[["gx","gy"]], on=["gx","gy"]).groupby("segment").score.sum()
seg["share_in_top10pct_cells"] = (seg_in_top/seg.expected_senders).round(3)
dist = grid.groupby("district").agg(cells=("rank","size"), expected_senders=("expected_senders","sum"),
        likely_senders=("likely_senders","sum"), cells_in_top10pct=("rank", lambda r: int((r<=n10).sum()))).sort_values("expected_senders", ascending=False)

summary = dict(places_in_city=int(n_all), places_kept=int(len(pl)), places_scored_above_zero=int((pl.score>0).sum()),
    likely_senders=int((pl.score>=0.5).sum()), expected_senders=round(float(tot),1), cells=int(len(grid)),
    cells_with_any_place=int((grid.places>0).sum()), top10pct_cells=int(n10), share_expected_in_top10pct=round(float(share_top10),3),
    top10pct_area_km2=round(n10*CELL*CELL/1e6,1))
json.dump(summary, open(f"{out_dir}/summary.json","w"), indent=2)
grid.to_csv(f"{out_dir}/grid_500m.csv", index=False)
seg.to_csv(f"{out_dir}/segments.csv"); dist.to_csv(f"{out_dir}/districts.csv")
pl[pl.score>0][["id","name","cat","segment","score","confidence","lon","lat","gx","gy"]].to_csv(f"{out_dir}/scored_places.csv", index=False)
print(json.dumps(summary, indent=2)); print(seg.round(1).to_string()); print(dist.round(1).to_string())
print(grid.head(20)[["rank","district","neighbourhood","places","likely_senders","expected_senders","top_segment"]].round(1).to_string())

# map
ramp = ["#cce3fd","#9dc8f7","#519ced","#2370cd","#0f4a96"]
bins = [0, 5, 15, 40, 100, 10_000]
fig, ax = plt.subplots(figsize=(9, 6.4), dpi=200)
fig.subplots_adjust(left=0.01, right=0.99, bottom=0.04, top=0.88)
for geom in (city.geoms if city.geom_type=="MultiPolygon" else [city]):
    xs, ys = zip(*[to_xy(*c) for c in geom.exterior.coords]); ax.fill(xs, ys, color="#f3f3f3", zorder=0, lw=0)
cmap = ListedColormap(ramp); norm = BoundaryNorm(bins, cmap.N)
for r in grid.itertuples():
    if r.expected_senders <= 0: continue
    ax.add_patch(plt.Rectangle((r.gx*CELL+15, r.gy*CELL+15), CELL-30, CELL-30, color=cmap(norm(r.per_km2)), lw=0, zorder=1))
for n, g in districts:
    for geom in (g.geoms if g.geom_type=="MultiPolygon" else [g]):
        xs, ys = zip(*[to_xy(*c) for c in geom.exterior.coords]); ax.plot(xs, ys, color="#6b6b6b", lw=0.6, zorder=2)
    c = g.representative_point(); cx, cy = to_xy(c.x, c.y)
    ax.text(cx, cy, n, fontsize=7.5, color="#3a3a3a", ha="center", va="center", zorder=4,
            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.7))
for r in grid.head(10).itertuples():
    ax.add_patch(plt.Rectangle((r.gx*CELL, r.gy*CELL), CELL, CELL, fill=False, ec="#1a1a1a", lw=1.2, zorder=3))
ax.set_aspect("equal"); ax.axis("off")
xs = [to_xy(*c)[0] for g in (city.geoms if city.geom_type=="MultiPolygon" else [city]) for c in g.exterior.coords]
ys = [to_xy(*c)[1] for g in (city.geoms if city.geom_type=="MultiPolygon" else [city]) for c in g.exterior.coords]
ax.set_xlim(min(xs)-300, max(xs)+300); ax.set_ylim(min(ys)-300, max(ys)+300)
from matplotlib.patches import Patch
labels = ["under 5","5 to 15","15 to 40","40 to 100","100 or more"]
leg = ax.legend([Patch(color=c) for c in ramp]+[Patch(fill=False, ec="#1a1a1a", lw=1.2)], labels+["Top 10 squares"],
          title="Likely senders per km²", loc="lower left", fontsize=7.5, title_fontsize=8, frameon=False)
fig.text(0.02, 0.965, "Where Amsterdam's likely same-day senders are", ha="left", fontsize=13, fontweight="bold")
fig.text(0.02, 0.925, f"{share_top10:.0%} of likely small-business senders sit in {area_share:.0%} of the city ({summary['top10pct_area_km2']} km²). "
             "Each square is 500 m.", ha="left", fontsize=8.5, color="#4a4a4a")
fig.text(0.02, 0.015, "Source: Overture Maps places, release 2026-11-18.0. Business types scored for same-day sending with an AI model and checked by hand. "
         "Public data only; not Uber data.", fontsize=6, color="#6b6b6b")
fig.savefig(f"{out_dir}/amsterdam_sender_map.png", facecolor="white")
