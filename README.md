# Amsterdam same-day sender map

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
