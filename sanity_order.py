"""End-to-end sanity check (stdlib only): build the ordered choice list for a
sample candidate and print the head/tail + list health, so we can eyeball that
reaches lead and safe picks trail.

Usage:
    python3 sanity_order.py [adv_rank] [main_rank] [home_state]
Default: Advanced 1500 / Main 18000 / home state Rajasthan, female (both pools).
"""
import csv, sys
import scoring as S
import lookups as L

adv = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
main = int(sys.argv[2]) if len(sys.argv) > 2 else 18000
home = sys.argv[3] if len(sys.argv) > 3 else "Rajasthan"
LAM = S.DEFAULT_LAMBDA
BUF = S.DEFAULT_BUFFER
P_MIN = 0.02

rows = list(csv.DictReader(open("JoSAA.csv")))

enriched = []
for r in rows:
    inst = r["Institute"]
    typ = L.institute_type(inst)
    state = L.institute_state(inst)
    quota = r["Quota"]
    # Home-state quota eligibility: IIT/AI -> AI; in-state NIT/GFTI -> HS; else OS.
    if typ == "IIT":
        eligible = quota == "AI"
    elif quota == "AI":
        eligible = True
    elif quota == "HS":
        eligible = (state == home)
    elif quota == "OS":
        eligible = (state != home)
    else:  # GO/JK/LA special quotas off by default
        eligible = False
    if not eligible:
        continue

    R = adv if typ == "IIT" else main
    O = S.parse_rank(r["Opening Rank"])
    C = S.parse_rank(r["Closing Rank"])
    if O is None or C is None:
        continue
    p = S.admit_prob(R, O, C, buffer=BUF)
    if p < P_MIN:
        continue
    t = S.tier(R, O, C, buffer=BUF)
    enriched.append({
        "inst": inst, "type": typ, "state": state,
        "branch": L.clean_program(r["Program"] if "Program" in r else r["Academic Program Name"]),
        "family": L.branch_family(r["Academic Program Name"]),
        "quota": quota, "gender": "F-only" if r["Gender"].startswith("Female") else "GN",
        "R": R, "O": O, "C": C, "p": p, "tier": t,
        "weight": 1.0,
        "key": S.composite_key(p, 1.0, lam=LAM),
    })

enriched.sort(key=lambda x: (-x["key"], x["p"], x["inst"], x["branch"]))

print(f"Candidate: Advanced={adv}  Main={main}  home={home}  (female: both pools)")
print(f"Eligible+above-floor choices: {len(enriched)}  | lambda={LAM} buffer={BUF}\n")

def show(rs):
    for i, x in enumerate(rs, 1):
        print(f"{x['_rank']:>4} {x['tier']:<9} {x['p']*100:5.1f}%  "
              f"{x['type']:<5} {x['gender']:<6} {x['branch'][:38]:<38} "
              f"R{x['R']} O{x['O']} C{x['C']}  | {x['inst'][:30]}")

for i, x in enumerate(enriched, 1):
    x["_rank"] = i

print("=== TOP 20 (should be hardest reaches) ===")
show(enriched[:20])
print("\n=== BOTTOM 15 (should be safest backups) ===")
show(enriched[-15:])

h = S.list_health(enriched)
print("\n=== LIST HEALTH ===")
print(f"choices: {h['n']}")
print(f"P(land >=1 seat):          {h['p_any']*100:.1f}%")
print(f"P(>=1 Safe/Target seat):   {h['p_safe_target']*100:.1f}%")
print(f"expected first-allotment position: "
      f"{h['expected_position']:.1f}" if h['expected_position'] else "n/a")
print(f"tier counts: {h['tier_counts']}")
