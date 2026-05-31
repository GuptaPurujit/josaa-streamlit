"""
JoSAA Choice-Filling Helper — interactive Streamlit app.

Run:
    pip install -r requirements.txt
    streamlit run app.py

Uses last year's (2025 Round-1, OPEN category) opening/closing ranks as a
forecast to recommend the ORDER in which to fill college->branch choices:
reach choices first, then in-reach, then safe — with tunable per-college
weights and rich filters.

Pure logic lives in scoring.py / lookups.py (stdlib, unit-tested).
"""
import io
import json

import pandas as pd
import streamlit as st

import scoring as S
import lookups as L

CSV_PATH = "JoSAA.csv"
CLIPPED_REPORT = "clipped_rows_report.csv"
TYPES = ["IIT", "NIT", "IIIT", "IIEST", "GFTI"]

st.set_page_config(page_title="JoSAA Choice Helper", layout="wide")


# ---------------------------------------------------------------------------
# Load + enrich (cached once; the CSV is static)
# ---------------------------------------------------------------------------
@st.cache_data
def load_enriched():
    df = pd.read_csv(CSV_PATH, dtype=str).fillna("")
    df = df.rename(columns={"Academic Program Name": "Program"})

    # Rows whose names the source PDF clipped beyond repair -> flag for manual review.
    unresolved_idx = set()
    try:
        rep = pd.read_csv(CLIPPED_REPORT)
        for _, rr in rep.iterrows():
            if str(rr.get("status", "")).strip().upper() == "UNRESOLVED":
                # csv_row is 1-based incl. header (+2 vs 0-based data idx)
                unresolved_idx.add(int(rr["csv_row"]) - 2)
    except Exception:
        pass

    rec = []
    for i, r in df.iterrows():
        inst = r["Institute"]
        typ = L.institute_type(inst)
        state = L.institute_state(inst)
        O = S.parse_rank(r["Opening Rank"])
        C = S.parse_rank(r["Closing Rank"])
        fl = L.program_flags(r["Program"])
        flags = []
        if O is not None and C is not None and O > C:
            flags.append("inverted O>C")
        if state == "Unknown":
            flags.append("ambiguous institute")
        if i in unresolved_idx:
            flags.append("clipped name")
        rec.append({
            "Institute": inst,
            "Type": typ,
            "State": state,
            "Branch": L.clean_program(r["Program"]),
            "Family": L.branch_family(r["Program"]),
            "Quota": r["Quota"],
            "GenderPool": "Female-only" if r["Gender"].startswith("Female") else "Gender-Neutral",
            "Opening": O,
            "Closing": C,
            "is_dual": fl["is_dual"],
            "is_mba": fl["is_mba"],
            "ambiguous": bool(flags) and ("ambiguous institute" in flags or "clipped name" in flags),
            "Flags": ", ".join(flags),
        })
    out = pd.DataFrame(rec)
    out = out.dropna(subset=["Opening", "Closing"]).reset_index(drop=True)
    out["Opening"] = out["Opening"].astype(int)
    out["Closing"] = out["Closing"].astype(int)
    return out


df = load_enriched()
if "weights" not in st.session_state:
    st.session_state["weights"] = {}        # college -> float
weights = st.session_state["weights"]


# ---------------------------------------------------------------------------
# Sidebar — candidate profile & model knobs
# ---------------------------------------------------------------------------
st.sidebar.header("① Your details")
adv_rank = st.sidebar.number_input(
    "JEE Advanced rank — for IITs", min_value=0, value=1500, step=1,
    help="Your Advanced (CRL) rank. Used only for IITs. Put 0 if you didn't "
         "qualify for Advanced — IITs will then be hidden.")
main_rank = st.sidebar.number_input(
    "JEE Main rank — for NITs / IIITs / others", min_value=0, value=18000, step=1,
    help="Your Main (CRL) rank. Used for every non-IIT college.")

states = ["— I'll consider all of India —"] + L.all_states()
home_state = st.sidebar.selectbox(
    "Your home state", states, index=0,
    help="Home-state colleges (state NITs/GFTIs) have easier cutoffs for you. "
         "We apply that automatically. IITs are the same for everyone.")
home_state = None if home_state.startswith("—") else home_state

st.sidebar.header("② Ordering style")
lam = st.sidebar.slider(
    "Reaches first  ←→  Favourites first", 0.0, 1.0, S.DEFAULT_LAMBDA, 0.05,
    help="Left = list the hardest-to-get colleges first (recommended for JoSAA). "
         "Right = list the colleges you weighted highest first.")

with st.sidebar.expander("Advanced settings (optional)"):
    st.caption("Sensible defaults — only touch if you know what these do.")
    inc_fo = st.checkbox("Include Female-only (girl-quota) seats", value=True,
                         help="Girl-quota seats usually have easier cutoffs — extra options for you.")
    inc_gn = st.checkbox("Include Gender-Neutral seats", value=True)
    buffer = st.slider(
        "Cutoff cushion (later rounds are easier)", 0.0, 0.25, S.DEFAULT_BUFFER, 0.01,
        help="Last year's data is Round-1. Final-round cutoffs are looser; this "
             "assumes they loosen by this much.")
    p_min = st.slider("Hide near-impossible choices below this chance",
                      0.0, 0.20, 0.02, 0.01)
    far_reach_cap = st.number_input("Max long-shot choices to keep",
                                    min_value=0, value=25, step=5)
    inc_special = st.checkbox("Include GO/JK/LA special quotas", value=False,
                              help="Only if you specifically qualify for these.")


# ---------------------------------------------------------------------------
# Eligibility + scoring (depends on inputs -> recompute each run; fast for 2.4k)
# ---------------------------------------------------------------------------
def eligible_quota(row):
    q, typ, state = row["Quota"], row["Type"], row["State"]
    if typ == "IIT":
        return q == "AI"
    if q == "AI":
        return True
    if q == "HS":
        return home_state is not None and state == home_state
    if q == "OS":
        return home_state is None or state != home_state
    return inc_special  # GO/JK/LA


work = df.copy()
work = work[work.apply(eligible_quota, axis=1)]

# gender pools
allowed_pools = []
if inc_gn:
    allowed_pools.append("Gender-Neutral")
if inc_fo:
    allowed_pools.append("Female-only")
work = work[work["GenderPool"].isin(allowed_pools)] if allowed_pools else work.iloc[0:0]

# applicable rank per row
def applicable_rank(typ):
    return adv_rank if typ == "IIT" else main_rank

work = work.copy()
work["R"] = work["Type"].map(applicable_rank)
# IITs need a real Advanced rank
if adv_rank <= 0:
    work = work[work["Type"] != "IIT"]

work["p"] = work.apply(lambda r: S.admit_prob(r["R"], r["Opening"], r["Closing"], buffer), axis=1)
work["Tier"] = work.apply(lambda r: S.tier(r["R"], r["Opening"], r["Closing"], buffer), axis=1)


# ---------------------------------------------------------------------------
# Filters — only the two that matter most: what to study, and where (type).
# ---------------------------------------------------------------------------
all_fams = sorted(work["Family"].unique())

st.title("JoSAA choice-order helper")
st.write("Tell me your ranks on the left. I'll order your **college → branch** "
         "choices so the **hardest-to-get (reach)** options come first and the "
         "**safe** ones last — the order you should fill them in JoSAA.")
with st.expander("ℹ️ How to read this"):
    st.markdown(
        "- **Tier** — *Reach* = unlikely but worth trying first · *Target* = good "
        "chance · *Safe* = almost certain.\n"
        "- **Chance** — rough probability you'd get that seat, based on last year's "
        "cutoff vs your rank.\n"
        "- **Last-yr cutoff** — the opening–closing rank that got in last year "
        "(Round 1). Smaller = harder.\n"
        "- **Seat** — *Gender-Neutral* or *Female-only* (girl-quota, usually easier).\n"
        "- **Weight** — your preference for a college; raise it to push that "
        "college higher in the list.")

st.subheader("What do you want?")
presets = {
    "Everything": {},
    "Only CSE / AI / Maths-Computing": {"families": ["CSE & allied", "AI / DS / ML", "Math & Computing"]},
    "Only IITs": {"types": ["IIT"]},
    "Only my home-state NITs": {"types": ["NIT"], "home_only": True},
    "Core branches (Mech / Civil / Elec / Chem)":
        {"families": ["Mechanical", "Civil & Env", "Electrical (EE)", "Chemical"]},
}
preset_name = st.radio("Quick pick", list(presets.keys()), horizontal=True, key="preset_name")
preset = presets[preset_name]

# When the preset changes, push its selections into the widget state (before the
# widgets are created so the keyed multiselects pick them up).
if st.session_state.get("_prev_preset") != preset_name:
    st.session_state["_prev_preset"] = preset_name
    st.session_state["flt_types"] = [t for t in preset.get("types", TYPES) if t in TYPES]
    st.session_state["flt_fams"] = [x for x in preset.get("families", all_fams) if x in all_fams]
st.session_state.setdefault("flt_types", TYPES)
st.session_state.setdefault("flt_fams", all_fams)
st.session_state["flt_fams"] = [x for x in st.session_state["flt_fams"] if x in all_fams]

c1, c2 = st.columns(2)
with c1:
    sel_fams = st.multiselect("Branches (leave as-is for all)", all_fams, key="flt_fams")
with c2:
    sel_types = st.multiselect("College types (leave as-is for all)", TYPES, key="flt_types")

# "Only home-state NITs" needs the internal state map (no location filter shown).
home_only = preset.get("home_only", False)

# apply filters
f = work[work["Type"].isin(sel_types) & work["Family"].isin(sel_fams)].copy()
if home_only:
    f = f[f["State"] == home_state] if home_state else f.iloc[0:0]
    if not home_state:
        st.warning("Pick your **home state** on the left to use this option.")
f = f[f["p"] >= p_min]

if f.empty:
    st.info("No choices match right now. Try widening your **branches** or "
            "**college types**, or lower the chance cutoff under Advanced settings.")
    st.stop()


# ---------------------------------------------------------------------------
# Weights editor
# ---------------------------------------------------------------------------
st.subheader("⚖️ Prefer some colleges (optional)")
st.caption("Everyone starts at 1.0. Raise a college's number (up to 5) to pull its "
           "choices higher in your list; lower it (down to 0.1) to push them down. "
           "Skip this if you don't have strong preferences.")

colleges = sorted(f["Institute"].unique())
wt_rows = []
for c in colleges:
    sub = f[f["Institute"] == c]
    wt_rows.append({
        "College": c,
        "Type": sub["Type"].iloc[0],
        "State": sub["State"].iloc[0],
        "#choices": int(len(sub)),
        "Weight": float(weights.get(c, 1.0)),
    })
wt_df = pd.DataFrame(wt_rows)

cset1, cset2, cset3 = st.columns([2, 1, 1])
with cset1:
    boost = st.multiselect("Quick-boost colleges", colleges)
with cset2:
    boost_val = st.number_input("set weight to", 0.1, 5.0, 2.0, 0.1)
with cset3:
    st.write("")
    if st.button("Apply boost") and boost:
        for c in boost:
            weights[c] = float(boost_val)
        st.rerun()

edited = st.data_editor(
    wt_df, hide_index=True, use_container_width=True, height=240,
    column_config={
        "Weight": st.column_config.NumberColumn(min_value=0.1, max_value=5.0, step=0.1),
        "#choices": st.column_config.NumberColumn(disabled=True),
    },
    disabled=["College", "Type", "State"],
)
# persist edits
for _, r in edited.iterrows():
    weights[r["College"]] = float(r["Weight"])

wcol1, wcol2, wcol3 = st.columns(3)
with wcol1:
    if st.button("Reset all weights"):
        st.session_state["weights"] = {}
        st.rerun()
with wcol2:
    st.download_button("⬇️ Save weights (JSON)",
                       data=json.dumps(weights, indent=2),
                       file_name="josaa_weights.json", mime="application/json")
with wcol3:
    up = st.file_uploader("Load weights JSON", type="json", label_visibility="collapsed")
    if up is not None:
        try:
            st.session_state["weights"] = {k: float(v) for k, v in json.load(up).items()}
            st.rerun()
        except Exception as e:
            st.error(f"Bad weights file: {e}")


# ---------------------------------------------------------------------------
# Ordering (reach-first, weight-aware) + far-reach cap
# ---------------------------------------------------------------------------
f["Weight"] = f["Institute"].map(lambda c: float(weights.get(c, 1.0)))
f["key"] = f.apply(lambda r: S.composite_key(r["p"], r["Weight"], lam), axis=1)
f = f.sort_values(by=["key", "p", "Weight", "Institute", "Branch"],
                  ascending=[False, True, False, True, True]).reset_index(drop=True)

# cap far-reaches (keep the most desirable/closest ones, which are already first
# among far-reaches due to the sort)
if far_reach_cap >= 0:
    is_fr = f["Tier"] == "Far-reach"
    fr_idx = f[is_fr].index.tolist()
    drop = set(fr_idx[far_reach_cap:])
    if drop:
        f = f.drop(index=drop).reset_index(drop=True)

f.insert(0, "#", range(1, len(f) + 1))
f["p%"] = (f["p"] * 100).round(1)


# ---------------------------------------------------------------------------
# List-health strip
# ---------------------------------------------------------------------------
st.subheader("📋 Your fill order")
health_rows = [{"p": r["p"], "tier": r["Tier"]}
               for _, r in f.iterrows() if "ambiguous institute" not in r["Flags"]]
h = S.list_health(health_rows)

m = st.columns(4)
m[0].metric("Choices in your list", h["n"])
m[1].metric("Chance you get some seat", f"{h['p_any']*100:.0f}%")
safe_p = h["p_safe_target"] * 100
dot = "🟢" if safe_p >= 95 else ("🟠" if safe_p >= 80 else "🔴")
m[2].metric("Chance of a safe seat", f"{dot} {safe_p:.0f}%")
m[3].metric("You'll likely land around #",
            f"{h['expected_position']:.0f}" if h["expected_position"] else "—")
tc = h["tier_counts"]
st.caption(f"In this list: {tc['Reach'] + tc['Far-reach']} reaches · "
           f"{tc['Target']} targets · {tc['Safe']} safe.")
if safe_p < 95:
    st.warning("⚠️ Weak safety net. Add a few safe colleges (widen your branches or "
               "college types) so the **chance of a safe seat** is at least 95%.")
if (f["Flags"] != "").any():
    st.info("A few rows have a ⚠️ note — the source PDF had an odd or cut-off entry "
            "there. Double-check those against the official JoSAA site.")


# ---------------------------------------------------------------------------
# Output table + export — only the columns a student actually needs.
# ---------------------------------------------------------------------------
disp = f.copy()
disp["Chance"] = (disp["p"] * 100).round().astype(int)   # numeric -> sorts properly
# Which of your two ranks this row's cutoff is compared against.
disp["Rank used"] = disp["Type"].map(lambda t: "JEE Advanced" if t == "IIT" else "JEE Main")
disp = disp.rename(columns={"Institute": "College", "GenderPool": "Seat", "Flags": "Note"})
show_cols = ["#", "Tier", "Chance", "College", "Branch", "Seat",
             "Rank used", "Opening", "Closing", "Weight", "Note"]
disp = disp[show_cols]
st.caption("Tip: click any column header to sort (e.g. **Closing** for last year's cutoff). "
           "Click again to reverse.")
st.dataframe(
    disp, hide_index=True, use_container_width=True, height=560,
    column_config={
        "Chance": st.column_config.NumberColumn("Chance", format="%d%%",
                                                help="Rough probability you'd get this seat."),
        "Rank used": st.column_config.TextColumn(
            "Rank used",
            help="Which of your ranks the cutoff is compared against: IITs use your "
                 "JEE Advanced rank; all other colleges use your JEE Main rank."),
        "Opening": st.column_config.NumberColumn("Opening (last yr)",
                                                 help="Best rank that got in last year (Round 1)."),
        "Closing": st.column_config.NumberColumn("Closing (last yr)",
                                                 help="Last rank that got in last year — your key cutoff."),
        "Weight": st.column_config.NumberColumn("Weight", format="%.1f"),
    },
)

e1, e2 = st.columns(2)
with e1:
    buf = io.StringIO(); disp.to_csv(buf, index=False)
    st.download_button("⬇️ Download full ordered list (CSV)", buf.getvalue(),
                       file_name="josaa_choice_list.csv", mime="text/csv")
with e2:
    slim = f.rename(columns={"Institute": "College", "GenderPool": "Seat"})[["#", "College", "Branch", "Seat"]]
    buf2 = io.StringIO(); slim.to_csv(buf2, index=False)
    st.download_button("⬇️ Download JoSAA-ready order (College+Branch)", buf2.getvalue(),
                       file_name="josaa_fill_order.csv", mime="text/csv")

st.caption("Forecast only — built on 2025 Round-1 OPEN-category cutoffs. Final-round "
           "cutoffs differ; treat as guidance, not a guarantee. Always cross-check "
           "official JoSAA data before locking choices.")
