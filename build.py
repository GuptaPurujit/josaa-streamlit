import re, csv, html
from collections import Counter, defaultdict

def col_of(x):
    if x < 160:  return 0
    if x < 270:  return 1
    if x < 315:  return 2
    if x < 358:  return 3
    if x < 450:  return 4
    if x < 512:  return 5
    return 6

word_re = re.compile(
    r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
rank_re = re.compile(r'^\d+(?:\.\d+)?P?$')
DISCLAIMER_START = "Terms"

with open('bbox.html', encoding='utf-8') as f:
    pages = re.split(r'<page ', f.read())[1:]

PAGE_H = 1000.0
words = []
for pi, page in enumerate(pages):
    raw = [(float(m.group(2)), float(m.group(1)), html.unescape(m.group(5)))
           for m in word_re.finditer(page)]
    cutoff = 10**9
    for ymin, xmin, txt in raw:
        if txt == DISCLAIMER_START and ymin > 400:
            cutoff = min(cutoff, ymin)
    for ymin, xmin, txt in raw:
        if ymin < 30 or ymin > 810 or ymin >= cutoff:
            continue
        words.append((pi * PAGE_H + ymin, xmin, txt, pi))

anchors = sorted(gy for (gy, x, t, pi) in words if col_of(x) == 5 and rank_re.match(t))
bounds = anchors + [10**18]

records, spans = [], []
for i, top in enumerate(anchors):
    nxt = bounds[i + 1]
    cells = {c: [] for c in range(7)}
    pset = set()
    for (gy, x, t, pi) in words:
        if top - 1 <= gy < nxt - 1:
            cells[col_of(x)].append((gy, x, t))
            pset.add(pi)
    records.append([' '.join(t for _, _, t in sorted(cells[c])) for c in range(7)])
    spans.append(len(pset) > 1)

# Deterministic gender restore (only female value in the dataset).
FEMALE = 'Female-only (including Supernumerary)'
for r in records:
    if r[4].startswith('Female-only') and r[4] != FEMALE:
        r[4] = FEMALE

# Suspect = row spans a page break (provably lost a wrap-line) OR program not closed.
suspect = [i for i, r in enumerate(records)
           if spans[i] or not r[1].rstrip().endswith(')')]
suspect_set = set(suspect)

# Trusted pools from NON-suspect rows only.
trusted_inst = {records[i][0] for i in range(len(records)) if i not in suspect_set}
trusted_prog = {records[i][1] for i in range(len(records)) if i not in suspect_set}
prog_by_inst = defaultdict(set)
for i in range(len(records)):
    if i not in suspect_set:
        prog_by_inst[records[i][0]].add(records[i][1])

def one_block_del(clipped, complete):
    a, b = clipped.split(), complete.split()
    if len(a) >= len(b):
        return False
    p = 0
    while p < len(a) and a[p] == b[p]:
        p += 1
    s = 0
    while s < len(a) - p and a[len(a)-1-s] == b[len(b)-1-s]:
        s += 1
    return p + s == len(a)

def resolve(clipped, pool):
    cands = {c for c in pool if one_block_del(clipped, c)}
    return next(iter(cands)) if len(cands) == 1 else None

repaired, unresolved = [], []
for i in suspect:
    r = records[i]
    old = list(r)
    note = []
    # Institute: only repair if it's not already a trusted full name.
    if r[0] not in trusted_inst:
        c = resolve(r[0], trusted_inst)
        if c:
            r[0] = c; note.append('institute')
    # Program: only repair if it's not already a trusted full name.
    if r[1] not in trusted_prog:
        c = resolve(r[1], prog_by_inst.get(r[0], set()))
        if not c:                       # fall back to global program pool
            c = resolve(r[1], trusted_prog)
        if c:
            r[1] = c; note.append('program')
    if note:
        repaired.append((i, old, list(r), note))
    # remaining issue?
    if r[0] not in trusted_inst or r[1] not in trusted_prog:
        unresolved.append(i)

with open('JoSAA.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['Institute', 'Academic Program Name', 'Quota', 'Seat Type',
                'Gender', 'Opening Rank', 'Closing Rank'])
    w.writerows(records)

print('total records      :', len(records))
print('quota              :', dict(Counter(r[2] for r in records)))
print('gender             :', dict(Counter(r[4] for r in records)))
print('rank format ok     :', all(rank_re.match(r[5]) and rank_re.match(r[6]) for r in records))
print('suspect (clipped)  :', len(suspect))
print('verifiably repaired:', len(repaired))
print('unresolved         :', len(unresolved))

with open('clipped_rows_report.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['csv_row', 'status', 'Institute', 'Academic Program Name',
                'Quota', 'Gender', 'Opening Rank', 'Closing Rank'])
    for i in suspect:
        r = records[i]
        status = 'repaired' if any(x[0] == i for x in repaired) else 'flagged'
        if i in unresolved:
            status = 'UNRESOLVED'
        w.writerow([i+2, status, r[0], r[1], r[2], r[4], r[5], r[6]])

print('\n--- still UNRESOLVED (left as-extracted, may miss a name fragment) ---')
for i in unresolved:
    r = records[i]
    print(f'  row {i+2}: {r[2]:>2} | inst="{r[0]}" | prog="{r[1]}"')
