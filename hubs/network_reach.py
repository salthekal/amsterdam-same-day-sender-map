"""Swap the travel-time estimate for real OpenStreetMap bike routes.

Run on a machine that can reach the Overpass API (most home networks):
    pip install osmnx h3 pandas numpy
    python hubs/network_reach.py && python hubs/engine.py
It writes data/reach_network.csv (minutes from each candidate hub to each hex centroid),
which engine.py then uses instead of the straight-line x detour estimate.
"""
from pathlib import Path
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SPEED = 15.0
u = pd.read_csv(ROOT / "outputs" / "hubs" / "hexes.csv")
cand = u.sort_values("smoothed", ascending=False).head(300)
b = 0.02
G = ox.graph_from_bbox((u.lon.min() - b, u.lat.min() - b, u.lon.max() + b, u.lat.max() + b), network_type="bike")
for _, _, d in G.edges(data=True):
    d["minutes"] = d["length"] / 1000 / SPEED * 60
hex_nodes = ox.distance.nearest_nodes(G, u.lon.values, u.lat.values)
cand_nodes = ox.distance.nearest_nodes(G, cand.lon.values, cand.lat.values)
M = np.full((len(cand), len(u)), np.inf)
for i, cn in enumerate(cand_nodes):
    dist = nx.single_source_dijkstra_path_length(G, cn, cutoff=30, weight="minutes")
    M[i] = [dist.get(n, np.inf) for n in hex_nodes]
(ROOT / "data").mkdir(exist_ok=True)
pd.DataFrame(M, index=cand.hex, columns=u.hex).to_csv(ROOT / "data" / "reach_network.csv")
print("saved", M.shape)
