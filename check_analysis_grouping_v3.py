"""
Analysis grouping, third pass: external categorisation.

Record of what came before, which belongs in the amendment
-----------------------------------------------------------
Pass 1  grouped on the first segment of the ABO node path. Returned VIABLE
        (12 groups, 278 products, 69.5%) but the groups included Products 47,
        Departments 28, カテゴリー別 16 and Categories 5. Those are container
        segments, not categories. The check was defective, not the data.

Pass 2  skipped container segments and excluded non-Latin trees. Groups became
        meaningful but coverage fell to 58%, below the unchanged 60% threshold.
        Verdict NOT VIABLE. Two further artifacts surfaced: Women 22 and Men 5
        are apparel department segments, and 52 products are unassignable
        (41 with no node, 11 never leaving a container).

Conclusion: the ABO node tree is not a sound basis for analysis grouping. It is
abandoned rather than patched again.

This pass
---------
Groups on the Amazon Reviews 2023 category from linked_asins.json. Every
sampled product carries one by construction, since the sampling frame was
defined as ABO items present in that identifier map (Protocol 5.2). The
categorisation is external to ABO and independent of anything measured here.

Thresholds are unchanged: at least 5 groups of at least 10 products, covering
at least 60 percent of the sample.

Why choosing among groupings here does not bias results: no generation has been
run and no metric computed. There is no outcome for this choice to be steered
toward. If this pass also fails, the correct response is to amend Protocol
section 9 to drop per-group reporting, not to try a fourth grouping.

Output: grouping_check_v3.json
"""

import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone

MIN_USABLE_GROUP = 10
MIN_GROUPS = 5
MIN_COVERAGE = 0.60

for f in ("sample_400.json", "linked_asins.json"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")

with open("sample_400.json") as fh:
    sample = json.load(fh)
with open("linked_asins.json") as fh:
    linked = json.load(fh)

print("=" * 70)
print("GROUPING ON EXTERNAL AMAZON REVIEWS CATEGORY")
print("=" * 70)

groups = Counter()
missing = []
for iid in sample:
    cat = linked.get(iid)
    if cat:
        groups[cat] += 1
    else:
        missing.append(iid)

usable = {g: n for g, n in groups.items() if n >= MIN_USABLE_GROUP}
small = {g: n for g, n in groups.items() if n < MIN_USABLE_GROUP}
coverage = sum(usable.values()) / len(sample)

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "n_products": len(sample),
    "criteria": {
        "min_usable_group": MIN_USABLE_GROUP,
        "min_groups": MIN_GROUPS,
        "min_coverage": MIN_COVERAGE,
        "note": "thresholds identical to passes 1 and 2",
    },
    "prior_passes": {
        "pass1_node_first_segment": "VIABLE but defective: container segments counted as groups",
        "pass2_node_container_skipped": "NOT VIABLE: coverage 0.58 < 0.60",
    },
    "n_groups": len(groups),
    "n_missing_category": len(missing),
    "missing_examples": missing[:10],
    "groups": dict(groups.most_common()),
    "n_usable_groups": len(usable),
    "products_in_usable_groups": sum(usable.values()),
    "coverage": round(coverage, 4),
    "n_small_groups": len(small),
    "products_in_small_groups": sum(small.values()),
}

print(f"\n  products                 : {len(sample)}")
print(f"  with a category          : {len(sample) - len(missing)} "
      f"({(len(sample)-len(missing))/len(sample):.1%})")
print(f"  distinct categories      : {len(groups)}")
print(f"  categories >= {MIN_USABLE_GROUP} products: {len(usable)}")
print(f"  coverage by those        : {sum(usable.values())} "
      f"({coverage:.1%}, threshold {MIN_COVERAGE:.0%})")

print("\n  full distribution:")
for g, n in groups.most_common():
    mark = "  " if n >= MIN_USABLE_GROUP else " *"
    print(f"    {n:4d}{mark} {g}")
print(f"\n  (* below the {MIN_USABLE_GROUP}-product threshold)")

if missing:
    print(f"\n  WARNING: {len(missing)} sampled products have no category, "
          f"which should be impossible given the frame definition.")
    print(f"  Examples: {missing[:5]}")

print("\n" + "=" * 70)
ok = len(usable) >= MIN_GROUPS and coverage >= MIN_COVERAGE
report["verdict"] = "VIABLE" if ok else "NOT VIABLE"

if ok:
    print("  VIABLE. Per-group reporting uses the external Amazon Reviews")
    print("  category. Products in below-threshold categories are pooled into")
    print("  an 'other' group, reported with its size, and excluded from")
    print("  per-group estimates rather than hidden.")
else:
    print("  NOT VIABLE. Three groupings have now failed. Do not attempt a")
    print("  fourth. Amend Protocol section 9 to drop per-group reporting and")
    print("  state that the sample is spread too thinly across 151 product")
    print("  types to support it. Pooled results over 400 paired observations")
    print("  still carry H1 to H3; the category-moderator analysis is lost and")
    print("  the manuscript says so.")
print("=" * 70)

with open("grouping_check_v3.json", "w") as fh:
    json.dump(report, fh, indent=2, ensure_ascii=False, default=str)
print("\n  written: grouping_check_v3.json")
