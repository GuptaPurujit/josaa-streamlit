"""
Pure-stdlib scoring / ordering / list-health logic for the JoSAA helper.

No third-party deps -> unit-testable without pandas/streamlit.

A "row" passed to list_health is a dict with at least keys:
    p     : admission probability in [0,1]
    tier  : one of TIERS
"""
import math

TIERS = ("Safe", "Target", "Reach", "Far-reach")

# Model defaults (exposed in the UI as advanced settings).
ALPHA = 0.5      # band slope: p~0.9 at opening, 0.5 at effective closing
BETA = 0.15      # reach-floor decay width (fraction of C_eff)
FLOOR_CAP = 0.05 # max probability assigned to a rank just past C_eff
DEFAULT_BUFFER = 0.10   # round-relaxation: treat closing as 10% looser
DEFAULT_LAMBDA = 0.35   # blend: 0=pure reach-first, 1=pure preference
WEIGHT_SCALE = 1.6      # desirability sensitivity to weight


def parse_rank(s):
    """Parse a rank cell to int. Handles 'P' suffix (preparatory list) and the
    '1019344.0' decimal source-quirk. Returns None if unparseable/empty."""
    if s is None:
        return None
    t = str(s).strip()
    if not t:
        return None
    t = t.rstrip("Pp").strip()
    try:
        return int(round(float(t)))
    except (ValueError, TypeError):
        return None


def _bands(O, C):
    """Return (O', C') with O'<=C' so an inverted source row (Opening>Closing)
    still yields a well-defined band."""
    lo, hi = (O, C) if O <= C else (C, O)
    return lo, hi


def admit_prob(R, O, C, buffer=DEFAULT_BUFFER):
    """Probability of securing AT LEAST this seat given applicable rank R and
    last year's opening/closing ranks O/C. Monotonically decreasing in R.

    ~0.9 at R=opening, 0.5 at the (buffer-relaxed) closing, small but nonzero
    floor for ranks beyond closing (final rounds relax cutoffs)."""
    if R is None or O is None or C is None:
        return 0.0
    lo, hi = _bands(O, C)
    C_eff = hi * (1.0 + buffer)
    w = max(hi - lo, 1)
    k = math.log(9.0) / (ALPHA * w)
    # guard exp overflow
    z = k * (R - C_eff)
    if z > 60:
        p_core = 0.0
    elif z < -60:
        p_core = 1.0
    else:
        p_core = 1.0 / (1.0 + math.exp(z))
    if R > C_eff:
        floor = FLOOR_CAP * math.exp(-(R - C_eff) / (BETA * C_eff))
    else:
        floor = 0.0
    return max(0.0, min(0.999, max(p_core, floor)))


def tier(R, O, C, buffer=DEFAULT_BUFFER):
    """Discrete reach tier derived from rank bands (agrees with admit_prob)."""
    if R is None or O is None or C is None:
        return "Far-reach"
    lo, hi = _bands(O, C)
    C_eff = hi * (1.0 + buffer)
    if R <= lo:
        return "Safe"
    if R <= C_eff:
        return "Target"
    if R <= 1.10 * C_eff:
        return "Reach"
    return "Far-reach"


def desirability(weight):
    """Map a college/branch weight (0.1..5.0, default 1.0) to a [0,1]
    desirability. Strictly increasing in weight; weight 1.0 -> 0.5."""
    try:
        w = float(weight)
    except (ValueError, TypeError):
        w = 1.0
    w = max(w, 1e-6)
    return 1.0 / (1.0 + math.exp(-math.log(w) / WEIGHT_SCALE))


def composite_key(p, weight, lam=DEFAULT_LAMBDA):
    """Composite sort key (HIGHER = earlier in the fill order).

    key = (1-lam)*reach_score + lam*desirability(weight)
    reach_score = 1-p  -> reaches (low p) rank first.
    For lam>0 the key strictly increases with weight (monotone preference)."""
    reach_score = 1.0 - p
    return (1.0 - lam) * reach_score + lam * desirability(weight)


def list_health(rows):
    """Aggregate health metrics over the FINAL ordered/filtered list.

    rows: iterable of dicts with 'p' and 'tier'. Rows flagged ambiguous should
    be excluded by the caller before passing in (they have no reliable p).
    Treats choices as independent Bernoulli (a simplification)."""
    rows = [r for r in rows if r.get("p") is not None]
    n = len(rows)
    if n == 0:
        return {
            "n": 0, "p_any": 0.0, "p_safe_target": 0.0,
            "expected_position": None, "tier_counts": {t: 0 for t in TIERS},
        }

    def p_at_least_one(ps):
        prod = 1.0
        for p in ps:
            prod *= (1.0 - p)
        return 1.0 - prod

    all_ps = [r["p"] for r in rows]
    st_ps = [r["p"] for r in rows if r.get("tier") in ("Safe", "Target")]

    # Expected position (1-based) of the first successful allotment, walking the
    # ordered list top->down. Conditional on landing something.
    exp_num = 0.0
    surv = 1.0  # P(all earlier choices failed)
    for i, r in enumerate(rows, start=1):
        p = r["p"]
        exp_num += i * p * surv
        surv *= (1.0 - p)
    p_any = 1.0 - surv
    expected_position = (exp_num / p_any) if p_any > 1e-9 else None

    counts = {t: 0 for t in TIERS}
    for r in rows:
        counts[r.get("tier", "Far-reach")] = counts.get(r.get("tier", "Far-reach"), 0) + 1

    return {
        "n": n,
        "p_any": p_any,
        "p_safe_target": p_at_least_one(st_ps),
        "expected_position": expected_position,
        "tier_counts": counts,
    }
