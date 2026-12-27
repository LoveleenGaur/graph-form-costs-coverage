"""
Check the proposed analysis-level grouping before amending the protocol.

Problem
-------
The drawn sample spreads 400 products over 151 product_type strata, about 2.6
per stratum, many with one. Protocol v1.0 section 9 promises per-stratum
results alongside pooled results, which is not possible at that granularity.

Proposal
--------
Keep the sample. Report per-group results at a coarser level derived from the
ABO node path, whose top-level segment is a real browse category
(/Categories/<TOP>/...). product_type remains the sampling stratum; node top
level becomes the analysis group.

This script tests whether that grouping actually yields usable group sizes. If
it does not, the proposal is wrong and we find another one. It decides nothing
by itself; it produces the evidence for the amendment.

Requires sample_400.json. Runs in seconds, no downloads.

Output: grouping_check.json
"""

import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

MIN_USABLE_GROUP = 10   # below this, a per-group estimate is not worth reporting

if not os.path.exists("sample_400.json"):
    sys.exit("sample_400.json not found. Run build_05_sample.py first.")

with open("sample_400.json") as fh:
    sample = json.load(fh)

print(f"{len(sample)} sampled products\n")


def top_level(record):
    """Top segment of the ABO node path, or None."""
    for n in (record.get("node") or []):
        name = n.get("node_name") if isinstance(n, dict) else None
        if not name:
            continue
        parts = [p for p in str(name).split("/") if p]
        # Paths observed start with 'Categories'; the next segment is the top.
        if parts and parts[0].lower() == "categories" and len(parts) > 1:
            return parts[1]
        if parts:
            return parts[0]
    return None


def depth_profile(record):
    out = []
    for n in (record.get("node") or []):
        name = n.get("node_name") if isinstance(n, dict) else None
        if name:
            out.append(len([p for p in str(name).split("/") if p]))
    return out


groups = Counter()
ungrouped = []
depths = Counter()
paths_per_product = Counter()

for iid, rec in sample.items():
    g = top_level(rec)
    if g:
        groups[g] += 1
    else:
        ungrouped.append(iid)
    for d in depth_profile(rec):
        depths[d] += 1
    paths_per_product[len(rec.get("node") or [])] += 1

usable = {g: n for g, n in groups.items() if n >= MIN_USABLE_GROUP}
small = {g: n for g, n in groups.items() if n < MIN_USABLE_GROUP}

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "n_products": len(sample),
    "min_usable_group": MIN_USABLE_GROUP,
    "n_groups": len(groups),
    "n_ungrouped": len(ungrouped),
    "ungrouped_examples": ungrouped[:10],
    "groups": dict(groups.most_common()),
    "n_usable_groups": len(usable),
    "products_in_usable_groups": sum(usable.values()),
    "n_small_groups": len(small),
    "products_in_small_groups": sum(small.values()),
    "node_path_depths": dict(sorted(depths.items())),
    "node_paths_per_product": dict(sorted(paths_per_product.items())),
}

print(f"groups formed        : {len(groups)}")
print(f"products ungrouped   : {len(ungrouped)} "
      f"({len(ungrouped)/len(sample):.1%}, node absent)")
print(f"groups >= {MIN_USABLE_GROUP} products: {len(usable)} "
      f"covering {sum(usable.values())} products "
      f"({sum(usable.values())/len(sample):.1%})")
print(f"groups <  {MIN_USABLE_GROUP} products: {len(small)} "
      f"covering {sum(small.values())} products")

print("\nfull group distribution:")
for g, n in groups.most_common():
    mark = "  " if n >= MIN_USABLE_GROUP else " *"
    print(f"  {n:4d}{mark} {g}")
print(f"\n  (* below the {MIN_USABLE_GROUP}-product threshold)")

print(f"\nnode path depth distribution: {dict(sorted(depths.items()))}")
print(f"node paths per product:       {dict(sorted(paths_per_product.items()))}")

# Verdict, stated as a rule fixed in advance rather than read off the numbers.
print("\n" + "=" * 70)
if len(usable) >= 5 and sum(usable.values()) / len(sample) >= 0.60:
    report["verdict"] = "VIABLE"
    print("  VIABLE: at least 5 usable groups covering at least 60% of the")
    print("  sample. The grouping supports per-group reporting.")
else:
    report["verdict"] = "NOT VIABLE"
    print("  NOT VIABLE: too few usable groups, or too little of the sample")
    print("  covered. Do not amend the protocol on this basis; the grouping")
    print("  needs to be defined differently.")
print("=" * 70)

with open("grouping_check.json", "w") as fh:
    json.dump(report, fh, indent=2, ensure_ascii=False, default=str)
print("\n  written: grouping_check.json")
