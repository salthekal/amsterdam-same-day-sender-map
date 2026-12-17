# Amsterdam Launch Engine: where to put courier hubs for a same-day delivery launch

Where should a same-day courier service put its first hubs in Amsterdam so the most likely senders are within a 10-minute bike ride? This builds on my v1 sender map (below) and turns a heatmap into a launch plan.

Public data only. No company data, and no claim about any company's own numbers.

![Launch map](outputs/hubs/launch_map.png)

## What is new in v2

1. **Uber H3 hexagons.** All 23,486 scored businesses (9,385.9 expected senders) go onto H3 resolution 9 hexes (about 0.1 km2 each): 1,345 occupied hexes plus their neighbours.
2. **Spatial smoothing.** Each hex is pulled toward the average of its neighbours, more strongly when it has few businesses, so a thin hex is not zero by chance. 1,019 hexes moved more than 20 places in the ranking, and 304 empty hexes now carry more than 0.5 expected senders.
3. **Uncertainty.** 200 bootstrap draws using the hand-check error rate (86 of 100 right, 10 wrong, 4 unclear) give every hex a 90% range.
4. **Hub optimisation.** A Maximum Coverage Location Problem, solved exactly as a mixed-integer program (SciPy HiGHS), picks 1 to 6 hubs from 300 candidate sites to cover the most expected senders within 10 minutes by bike.
5. **Baselines.** Two simpler plans to beat: hubs on the densest hexes, and hubs optimised on plain 2.5 km circles that ignore detours.

## Results

| Hubs | Optimised | Densest hexes | Straight-line circles |
|---:|---:|---:|---:|
| 1 | 41.0% | 41.0% | 40.6% |
| 2 | 52.0% | 43.1% | 48.9% |
| 3 | 63.7% | 43.3% | 47.0% |
| **4** | **70.5%** | **44.0%** | **48.0%** |
| 5 | 74.7% | 45.3% | 53.9% |
| 6 | 79.0% | 45.3% | 57.6% |

*Share of expected senders (smoothed) within 10 minutes by bike.*

- **4 hubs is the sensible launch size.** Each hub up to 4 adds at least 5 points; the 5th adds 4.2.
- **Placement beats size.** At 4 hubs, the optimised plan reaches 70.5% against 44.0% for hubs on the densest spots: 26.5 points more with the same number of hubs. Hubs on the densest hexes cover the same centre again and again.
- **No hub sits on the busiest hex.** The best plan rings the centre, so every hub's zone shares the dense core.
- **Robust to scoring errors** (90% range 70.2% to 70.7% at 4 hubs), but **sensitive to bike speed**: the same 4 hubs reach 42.5% at 12 km/h and 75.4% at 18 km/h. Real route times are the next thing to measure.

![Coverage curve](outputs/hubs/coverage_curve.png)

### Launch plan (4 hubs)

| Hub | Area | Expected senders | Top segments | Median / p90 min |
|---|---|---:|---|---|
| 1 | Stadionbuurt (Zuid) | 1,490 | Documents and print; fashion and alterations; online sellers and offices | 7.0 / 9.3 |
| 2 | near Vogeldorp (Noord) | 914 | Online sellers and offices; documents and print; fashion and alterations | 7.2 / 9.6 |
| 3 | near Rhijnspoorplein (Oost) | 2,505 | Fashion and alterations; online sellers and offices; documents and print | 7.2 / 9.8 |
| 4 | near Staatsliedenbuurt (West) | 2,480 | Fashion and alterations; online sellers and offices; documents and print | 7.7 / 9.8 |

Courier needs per hub as a scenario (ASSUMPTION: 0.1 to 0.3 sends per expected sender per day, 12 deliveries per courier shift) are in `outputs/hubs/hubs.csv`. Interactive map: `outputs/hubs/launch_map.html`.

## How I built this with AI

I used Claude (Claude Code) to write the H3, smoothing, bootstrap and optimisation code, the maps and the tests. I chose the method, set the assumptions, checked that totals match v1 (the tests assert it) and wrote the findings from `outputs/hubs/summary.json`.

## Limits

- **Travel time is an estimate:** straight-line distance x 1.3 (a typical urban cycling detour) at 15 km/h. Sensitivity runs use 12 and 18 km/h and detour factors of 1.2 and 1.4. Run `hubs/network_reach.py` on a machine that can reach the OpenStreetMap Overpass API to replace the estimate with real bike-network times; `engine.py` then uses them automatically.
- Sender scores are judgements about business types, not measured sends.
- Courier numbers are scenarios, not forecasts.
- Candidate sites are hex centres; real hubs need a lease, access and parking.

## Run

```
pip install h3 pandas numpy scipy matplotlib folium pytest
python hubs/engine.py
python hubs/viz.py
python -m pytest -q tests/test_hubs.py
# optional, real bike routes:
pip install osmnx && python hubs/network_reach.py && python hubs/engine.py && python hubs/viz.py
```

---

# v1: Amsterdam same-day sender map

A public-data case study: where in Amsterdam are the small businesses most likely to need same-day, send-an-item delivery, which kinds of business to start with, and how to test outreach in 4 weeks.

Built with public data only. It uses no Uber data and makes no claim about Uber's own numbers.

## Data
- Overture Maps places and division areas, release 2026-11-18.0 (open data, per-source licences listed in each row's `sources`).
- City boundary and district names come from the Overture division areas.
- Dutch statistics office (CBS) neighbourhood data was planned but its servers could not be reached from the build machine, so the map uses 500 m squares instead of official neighbourhoods.

## How it works
1. `get_overture.py` pulls places and areas for an Amsterdam box straight from Overture's public S3 bucket.
2. `scoring_table.csv` gives each business type a same-day sending score from 0 to 1, a segment and a one-line reason. The scores were drafted with an AI model (Claude) and reviewed by hand. `excluded.csv` lists types left out on purpose (food delivery, alcohol, tobacco, medicines, other delivery firms).
3. `build.py` keeps open places with Overture confidence of 0.5 or more inside the city, scores them, sums scores per 500 m square, ranks squares and districts, and draws the map.
4. `outputs/hand_check_100.csv` is a hand check of 100 random businesses scored 0.5 or more.

Run:
```
python3 code/get_overture.py places place ams_places.parquet
python3 code/get_overture.py divisions division_area ams_div.parquet
python3 code/build.py ams_places.parquet ams_div.parquet code outputs
```

## Main results
- 84,851 places inside Amsterdam; 71,797 kept after removing closed and low-confidence entries.
- 8,861 businesses scored 0.5 or more ("likely senders").
- 69% of the expected senders sit in the busiest 10% of the city's 500 m squares (111 squares, 27.8 km2).
- Hand check: 86 of 100 sampled businesses were the right type, 10 were the wrong type, 4 were unclear. Event planners and hotels were the noisiest types.

## Limits
- A score is a judgement about a business type, not a measured send rate. A real test would replace it with observed first sends.
- Overture categories are sometimes wrong (see the hand check) and some entries are old.
- Counts of businesses are not demand. Size, opening hours and online sales are not in the data.

## Data attribution
Places and boundaries: Overture Maps Foundation (overturemaps.org), release 2026-11-18.0, which includes data from OpenStreetMap contributors (ODbL) and other sources under the licences listed in each record. See https://docs.overturemaps.org/attribution
