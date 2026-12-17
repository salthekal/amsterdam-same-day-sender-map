import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
H = ROOT / "outputs" / "hubs"


def test_expected_senders_match_v1():
    p = pd.read_csv(ROOT / "outputs" / "scored_places.csv")
    u = pd.read_csv(H / "hexes.csv")
    assert abs(u.expected.sum() - p[p.score > 0].score.sum()) < 1e-6


def test_coverage_bounds_and_beats_baselines():
    c = pd.read_csv(H / "coverage_by_p.csv")
    assert ((c.optimised >= 0) & (c.optimised <= 1)).all()
    assert (c.optimised >= c.greedy_densest - 1e-9).all()
    assert (c.optimised >= c.naive_circles - 1e-9).all()
    assert c.optimised.is_monotonic_increasing


def test_hubs_are_candidate_hexes():
    s = json.loads((H / "summary.json").read_text())
    hubs = pd.read_csv(H / "hubs.csv")
    assert len(hubs) == s["launch_size"]
    assert (hubs.p90_min <= s["minutes"]).all()
