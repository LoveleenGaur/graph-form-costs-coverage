"""
Analysis grouping, second pass.

Why there is a second pass
--------------------------
The first check returned VIABLE under the rule fixed in advance: 12 groups of
at least 10, covering 278 of 400 products. Inspection of the group names shows
that verdict cannot be trusted:

    Products        47
    Departments     28
    カテゴリー別      16
    Categories       5     (paths of depth 1, never reaching a category)

Those are generic container segments at the root of the node path, not product
categories. They are 96 products, 24 percent of the sample, and 4 of the 12
groups counted as usable. カテゴリー別 also shows that some node trees are
locale-specific, so their descendants will not merge with the English trees.

The first rule counted group sizes without checking that groups name anything.
That is a defect in the check. This pass fixes it and re-tests. The threshold
is NOT relaxed; two further criteria are added, and both are stated here before
the script is run:

  1. No group may be a generic container segment.
  2. Groups from non-Latin-script node trees are reported separately and are
     not counted toward coverage, because they cannot be compared with the
     Latin-script groups.

Verdict rule, unchanged in threshold: at least 5 usable groups covering at
least 60 percent of the sample, now measured only over semantically named,
Latin-script groups.

Requires sample_400.json. Runs in seconds, no downloads.

Output: grouping_check_v2.json
"""

import json
import os
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone

MIN_USABLE_GROUP = 10
MIN_GROUPS = 5
MIN_COVERAGE = 0.60

if not os.path.exists("sample_400.json"):
    sys.exit("sample_400.json not found. Run build_05_sample.py first.")

with open("sample_400.json") as fh:
    sample = json.load(fh)

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "n_products": len(sample),
    "criteria": {
        "min_usable_group": MIN_USABLE_GROUP,
        "min_groups": MIN_GROUPS,
        "min_coverage": MIN_COVERAGE,
        "note": "thresholds unchanged from pass 1; container and script "
                "criteria added because pass 1 counted meaningless groups",
    },
}


def segments(record):
    """All node paths for a record, as lists of segments."""
    out = []
    for n in (record.get("node") or []):
        name = n.get("node_name") if isinstance(n, dict) else None
        if name:
            parts = [p.strip() for p in str(name).split("/") if p.strip()]
            if parts:
                out.append(parts)
    return out


def is_latin(s):
    """True if the string is written in Latin script (ignoring punctuation)."""
    for ch in s:
        if ch.isalpha():
            try:
                if "LATIN" not in unicodedata.name(ch):
                    return False
            except ValueError:
                return False
    return True


# ---------------------------------------------------------------------------
# 1. What are the actual root segments? Discovered, not assumed.
# ---------------------------------------------------------------------------
print("=" * 70)
print("1. ROOT SEGMENTS, DISCOVERED FROM THE DATA")
print("=" * 70)

roots = Counter()
examples_by_root = defaultdict(list)
for iid, rec in sample.items():
    for parts in segments(rec):
        roots[parts[0]] += 1
        if len(examples_by_root[parts[0]]) < 3:
            examples_by_root[parts[0]].append("/".join(parts))

report["root_segments"] = dict(roots.most_common())
for r, n in roots.most_common():
    print(f"  {n:5d}  {r!r}  latin={is_latin(r)}")
    for ex in examples_by_root[r][:2]:
        print(f"           {ex[:110]}")

# A root is a generic container if it never behaves as a leaf-bearing
# category: it appears only at position 0 and its children vary widely.
CONTAINER_ROOTS = {r for r in roots if r.lower() in
                   {"categories", "products", "departments"}
                   or not is_latin(r)}
report["container_roots"] = sorted(CONTAINER_ROOTS)
print(f"\n  treated as generic containers: {sorted(CONTAINER_ROOTS)}")


# ---------------------------------------------------------------------------
# 2. Group on the first segment that is not a container
# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("2. GROUPING ON FIRST NON-CONTAINER SEGMENT")
print("=" * 70)


def group_of(record):
    """Returns (group, reason). Skips container segments."""
    for parts in segments(record):
        for seg in parts:
            if seg in CONTAINER_ROOTS:
                continue
            if not is_latin(seg):
                return seg, "non_latin"
            return seg, "ok"
    if not segments(record):
        return None, "no_node"
    return None, "container_only"


groups = Counter()
nonlatin = Counter()
unassigned = Counter()
for iid, rec in sample.items():
    g, why = group_of(rec)
    if why == "ok":
        groups[g] += 1
    elif why == "non_latin":
        nonlatin[g] += 1
    else:
        unassigned[why] += 1

usable = {g: n for g, n in groups.items() if n >= MIN_USABLE_GROUP}
small = {g: n for g, n in groups.items() if n < MIN_USABLE_GROUP}

report["groups_latin"] = dict(groups.most_common())
report["groups_non_latin"] = dict(nonlatin.most_common())
report["unassigned"] = dict(unassigned)
report["n_usable_groups"] = len(usable)
report["products_in_usable_groups"] = sum(usable.values())
report["coverage"] = round(sum(usable.values()) / len(sample), 4)

print(f"  Latin-script groups   : {len(groups)}")
print(f"  non-Latin groups      : {len(nonlatin)} "
      f"({sum(nonlatin.values())} products, reported separately)")
print(f"  unassigned            : {sum(unassigned.values())} {dict(unassigned)}")
print(f"\n  groups with >= {MIN_USABLE_GROUP} products: {len(usable)}, "
      f"covering {sum(usable.values())} "
      f"({sum(usable.values())/len(sample):.1%})")

print("\n  usable groups:")
for g, n in sorted(usable.items(), key=lambda kv: -kv[1]):
    print(f"    {n:4d}  {g}")
print(f"\n  {len(small)} groups below threshold, "
      f"{sum(small.values())} products:")
for g, n in sorted(small.items(), key=lambda kv: -kv[1])[:15]:
    print(f"    {n:4d}  {g}")
if nonlatin:
    print("\n  non-Latin groups (excluded from coverage):")
    for g, n in nonlatin.most_common():
        print(f"    {n:4d}  {g}")


# ---------------------------------------------------------------------------
# 3. Verdict
# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
ok = (len(usable) >= MIN_GROUPS
      and sum(usable.values()) / len(sample) >= MIN_COVERAGE)
report["verdict"] = "VIABLE" if ok else "NOT VIABLE"

if ok:
    print("  VIABLE. Groups are semantically named, Latin-script, and meet")
    print("  the unchanged size and coverage thresholds.")
    print("  Products outside usable groups are reported as an 'other'")
    print("  category and excluded from per-group estimates, not hidden.")
else:
    print("  NOT VIABLE under the corrected criteria.")
    print("  Do not amend the protocol on this basis. Per-group reporting")
    print("  needs a different grouping, or Protocol section 9 needs to drop")
    print("  the per-stratum promise and say so explicitly.")
print("=" * 70)

with open("grouping_check_v2.json", "w") as fh:
    json.dump(report, fh, indent=2, ensure_ascii=False, default=str)
print("\n  written: grouping_check_v2.json")
