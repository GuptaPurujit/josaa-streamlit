# JoSAA Choice-Filling Helper

Turns last year's JoSAA cutoffs (`JoSAA.csv`, 2025 Round-1, OPEN category) into a
forecast that orders your **college → branch** choices **reach-first → safe**, with
tunable **per-college weights** and rich **filters**.

## What it does
- Scores every (institute, branch, quota, gender) row by an **admission probability**
  using your rank vs last year's opening/closing ranks.
- **Two rank systems handled correctly**: IIT rows are scored against your **JEE Advanced**
  rank; NIT/IIIT/GFTI rows against your **JEE Main** rank (chosen by institute *type*).
- **Home-state quota**: in-state NIT/GFTI use HS cutoffs, others OS; IITs are All-India.
- **Female profile**: includes both Gender-Neutral and Female-only (supernumerary) seats.
- **Reach-first ordering** with a blend slider (0 = pure probability order, 1 = pure
  preference) and **weights** (raise a college's weight → its choices move up).
- **List health**: P(land ≥1 seat), P(≥1 safe/target seat), expected first-allotment
  position, tier counts.
- **Filters/scenarios**: institute type, branch family, location, closing-rank range,
  dual-degree/MBA toggles, and presets (CSE-everywhere, home-state NITs, IITs-only, core).
- **Export** the ordered list (full CSV + a slim JoSAA-ready College+Branch order).

## Files
| File | Purpose |
|---|---|
| `app.py` | Streamlit UI |
| `scoring.py` | probability / tier / ordering / list-health (pure stdlib) |
| `lookups.py` | institute→type, institute→state, branch families, name cleaning (pure stdlib) |
| `JoSAA.csv` | cleaned source cutoffs (2410 rows) |
| `clipped_rows_report.csv` | rows whose names the source PDF clipped (flagged in the app) |
| `test_logic.py` | stdlib unit tests (no install needed) |
| `sanity_order.py` | stdlib end-to-end ordering preview (no install needed) |

## Run the app
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Try it without installing anything (stdlib only)
```bash
python3 test_logic.py                       # unit tests
python3 sanity_order.py 1500 18000 Rajasthan  # adv_rank main_rank home_state
```

## Caveats
- Forecast only — built on **Round-1** cutoffs; final-round cutoffs are usually more
  lenient (use the round-relaxation buffer). Treat as guidance, not a guarantee.
- Category is **OPEN/General** only (the source PDF had no reserved-category data).
- A handful of rows have inverted (Opening > Closing) or clipped names in the source;
  they're kept and **flagged** in the table — verify those against official JoSAA data.
