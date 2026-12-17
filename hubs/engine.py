"""Amsterdam Launch Engine v2: H3 demand surface and courier hub optimisation.

Reads outputs/scored_places.csv (v1 output) and writes outputs/hubs/.
Bike reach uses network travel times from hubs/network_reach.py when
data/reach_network.csv exists; otherwise it estimates route length as
straight-line distance x a detour factor (labelled as an estimate).
"""
import json
from pathlib import Path

import h3
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "hubs"
OUT.mkdir(parents=True, exist_ok=True)

RES = 9                # H3 resolution 9, about 0.105 km2 per hex
PRIOR_N = 5            # smoothing strength, in businesses
N_CAND = 300           # candidate hub sites (top hexes by smoothed demand)
MINUTES = 10
SPEED = 15.0           # km/h, sensitivity 12 and 18
DETOUR = 1.3           # route length / straight-line distance (estimate), sensitivity 1.2 and 1.4
P_RANGE = range(1, 7)
N_BOOT = 200
RNG = np.random.default_rng(42)


def load():
    p = pd.read_csv(ROOT / "outputs" / "scored_places.csv")
    p = p[p.score > 0].copy()
    p["hex"] = [h3.latlng_to_cell(la, lo, RES) for la, lo in zip(p.lat, p.lon)]
    return p


def hex_table(p):
    g = p.groupby("hex").agg(expected=("score", "sum"), businesses=("score", "size"),
                             likely=("score", lambda s: int((s >= 0.5).sum()))).reset_index()
    # universe: occupied hexes plus their first ring, so empty neighbours count as zero
    ring = set()
    for hx in g.hex:
        ring.update(h3.grid_disk(hx, 1))
    u = pd.DataFrame({"hex": sorted(ring)}).merge(g, on="hex", how="left").fillna(0)
    u[["lat", "lon"]] = [h3.cell_to_latlng(h) for h in u.hex]
    # neighbourhood name from the v1 grid (mode over the hex's places)
    grid = pd.read_csv(ROOT / "outputs" / "grid_500m.csv")[["gx", "gy", "neighbourhood", "district"]]
    nb = p.merge(grid, on=["gx", "gy"], how="left").groupby("hex")[["neighbourhood", "district"]] \
        .agg(lambda s: s.mode().iat[0] if s.notna().any() else "")
    u = u.merge(nb, on="hex", how="left").fillna({"neighbourhood": "", "district": ""})
    seg = p.groupby(["hex", "segment"]).score.sum().reset_index().sort_values("score", ascending=False)
    u = u.merge(seg.groupby("hex").segment.first().rename("top_segment"), on="hex", how="left").fillna({"top_segment": ""})
    return u


def smooth(u, values=None):
    """Empirical-Bayes style shrinkage of each hex toward its first-ring mean."""
    x = u.expected.values if values is None else values
    idx = {h: i for i, h in enumerate(u.hex)}
    nbr_mean = np.empty(len(u))
    for i, h in enumerate(u.hex):
        nb = [idx[n] for n in h3.grid_ring(h, 1) if n in idx]
        nbr_mean[i] = x[nb].mean() if nb else 0.0
    w = u.businesses.values / (u.businesses.values + PRIOR_N)
    return w * x + (1 - w) * nbr_mean


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    la1, lo1, la2, lo2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * np.arcsin(np.sqrt(a))


def travel_minutes(cand, u, speed=SPEED, detour=DETOUR):
    """Minutes by bike from each candidate (rows) to each hex centroid (cols)."""
    net = ROOT / "data" / "reach_network.csv"
    if net.exists() and speed == SPEED and detour == DETOUR:
        m = pd.read_csv(net, index_col=0)
        return m.loc[cand.hex, u.hex].values, "network"
    d = haversine_km(cand.lat.values[:, None], cand.lon.values[:, None], u.lat.values[None, :], u.lon.values[None, :])
    return d * detour / speed * 60, "estimate"


def mclp(cover, demand, p):
    """Maximum Coverage Location Problem: choose p sites to maximise covered demand (exact MILP, HiGHS)."""
    from scipy.optimize import milp, LinearConstraint, Bounds
    from scipy.sparse import lil_matrix
    keep = np.where((demand > 0) & cover.any(0))[0]
    n_s, n_d = cover.shape[0], len(keep)
    c = np.r_[np.zeros(n_s), -demand[keep]]          # maximise covered demand
    A = lil_matrix((n_d + 1, n_s + n_d))
    for r, j in enumerate(keep):                     # y_j - sum_i a_ij x_i <= 0
        A[r, n_s + r] = 1
        for i in np.where(cover[:, j])[0]:
            A[r, i] = -1
    A[n_d, :n_s] = 1                                 # sum x_i = p
    lb = np.r_[np.full(n_d, -np.inf), p]; ub = np.r_[np.zeros(n_d), p]
    res = milp(c, constraints=LinearConstraint(A.tocsr(), lb, ub),
               integrality=np.r_[np.ones(n_s), np.zeros(n_d)], bounds=Bounds(0, 1),
               options={"time_limit": 120})
    return sorted(int(i) for i in np.where(res.x[:n_s] > 0.5)[0])


def covered_share(cover, demand, sites):
    if not sites:
        return 0.0
    return float(demand[cover[sites].any(0)].sum() / demand.sum())


def main():
    p = load()
    u = hex_table(p)
    u["smoothed"] = smooth(u)
    total = float(p.score.sum())
    assert abs(u.expected.sum() - total) < 1e-6

    # rank changes from smoothing
    r_raw = u.expected.rank(ascending=False, method="first")
    r_sm = u.smoothed.rank(ascending=False, method="first")
    occupied = u.businesses > 0
    moved = int(((r_raw - r_sm).abs() > 20)[occupied].sum())
    filled = int(((u.businesses == 0) & (u.smoothed > 0.5)).sum())

    # bootstrap uncertainty from the hand check: 86 right, 10 wrong, 4 unclear (counted as half)
    p_wrong_draws = RNG.beta(10 + 2 + 1, 86 + 2 + 1, N_BOOT)
    hex_pos = pd.Series(np.arange(len(u)), index=u.hex)
    pi = hex_pos.loc[p.hex].values
    boot = np.empty((N_BOOT, len(u)))
    for b, pw in enumerate(p_wrong_draws):
        keep = RNG.random(len(p)) >= pw
        vals = np.bincount(pi, weights=p.score.values * keep, minlength=len(u))
        boot[b] = smooth(u, vals)
    u["lo90"], u["hi90"] = np.percentile(boot, 5, axis=0), np.percentile(boot, 95, axis=0)

    # candidates
    cand = u.sort_values("smoothed", ascending=False).head(N_CAND).reset_index(drop=True)
    demand = u.smoothed.values
    tmin, mode = travel_minutes(cand, u)
    cover = tmin <= MINUTES
    # naive planning: straight-line 2.5 km circles (ignores detours)
    naive_cover = haversine_km(cand.lat.values[:, None], cand.lon.values[:, None],
                               u.lat.values[None, :], u.lon.values[None, :]) <= SPEED * MINUTES / 60

    res, chosen = [], {}
    for k in P_RANGE:
        opt = mclp(cover, demand, k)
        greedy = list(range(k))                      # the k densest hexes
        naive = mclp(naive_cover, demand, k)         # optimised on circles, judged on real reach
        boots = [covered_share(cover, bb, opt) for bb in boot]
        sens = {}
        for sp in (12.0, 18.0):
            t2, _ = travel_minutes(cand, u, speed=sp)
            sens[f"speed_{int(sp)}"] = covered_share(t2 <= MINUTES, demand, opt)
        for dt in (1.2, 1.4):
            t2, _ = travel_minutes(cand, u, detour=dt)
            sens[f"detour_{dt}"] = covered_share(t2 <= MINUTES, demand, opt)
        row = {"p": k, "optimised": covered_share(cover, demand, opt),
               "greedy_densest": covered_share(cover, demand, greedy),
               "naive_circles": covered_share(cover, demand, naive),
               "boot_p05": float(np.percentile(boots, 5)), "boot_p95": float(np.percentile(boots, 95)), **sens}
        res.append(row)
        chosen[k] = opt
    res = pd.DataFrame(res)
    res["marginal_gain"] = res.optimised.diff().fillna(res.optimised)
    res.to_csv(OUT / "coverage_by_p.csv", index=False)

    # launch size: last p whose marginal gain is at least 5 points
    big = res[res.marginal_gain >= 0.05]
    p_star = int(big.p.max()) if len(big) else 3

    # service zones for the chosen plan
    sites = chosen[p_star]
    t_sites = tmin[sites]
    best = t_sites.argmin(0)
    u["hub"] = np.where(t_sites.min(0) <= MINUTES, best + 1, 0)
    u["minutes_to_hub"] = t_sites.min(0)
    hubs = cand.iloc[sites].reset_index(drop=True).copy()
    hubs.insert(0, "hub_id", np.arange(1, len(hubs) + 1))
    rows = []
    seg_hex = p.groupby(["hex", "segment"]).score.sum().reset_index()
    for h in hubs.itertuples():
        z = u[u.hub == h.hub_id]
        tops = seg_hex[seg_hex.hex.isin(z.hex)].groupby("segment").score.sum().sort_values(ascending=False).head(3)
        w = z.smoothed.values
        order = np.argsort(z.minutes_to_hub.values)
        cum = np.cumsum(w[order]) / w.sum()
        med = float(z.minutes_to_hub.values[order][np.searchsorted(cum, 0.5)])
        p90 = float(z.minutes_to_hub.values[order][np.searchsorted(cum, 0.9)])
        exp_s = float(z.smoothed.sum())
        rows.append({"hub_id": h.hub_id, "neighbourhood": h.neighbourhood, "district": h.district,
                     "lat": round(h.lat, 5), "lon": round(h.lon, 5), "expected_senders": round(exp_s, 1),
                     "top_segments": "; ".join(tops.index), "median_min": round(med, 1), "p90_min": round(p90, 1),
                     **{f"couriers_send_rate_{r}": round(exp_s * r / 12, 1) for r in (0.1, 0.2, 0.3)}})
    hubs_out = pd.DataFrame(rows)
    hubs_out.to_csv(OUT / "hubs.csv", index=False)
    u.to_csv(OUT / "hexes.csv", index=False)

    r = res.set_index("p")
    summary = {
        "travel_time_mode": mode, "speed_kmh": SPEED, "detour_factor": DETOUR, "minutes": MINUTES,
        "h3_resolution": RES, "businesses_scored": int(len(p)), "expected_senders_total": round(total, 1),
        "hexes_occupied": int(occupied.sum()), "hexes_total_with_ring": int(len(u)),
        "smoothing": {"hexes_rank_moved_over_20": moved, "empty_hexes_filled_over_0_5": filled},
        "bootstrap_draws": N_BOOT, "candidates": N_CAND,
        "coverage": {int(k): {c: round(float(v), 4) for c, v in r.loc[k].items()} for k in r.index},
        "launch_size": p_star,
        "launch_plan": hubs_out.to_dict("records"),
        "covered_expected_senders_at_launch_size": round(float(demand[cover[sites].any(0)].sum()), 1),
        "share_of_occupied_hexes_covered": round(float((cover[sites].any(0) & occupied.values).sum() / occupied.sum()), 4),
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    print(res.round(3).to_string(index=False))
    print("launch size", p_star); print(hubs_out.to_string(index=False))
    print(json.dumps(summary["smoothing"]), mode)


if __name__ == "__main__":
    main()
