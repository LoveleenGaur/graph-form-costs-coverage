"""
RQ3 descriptive summary: do models use attributes recovered by reasoning?

Background
----------
H4 asked whether attributes present only through subproperty entailment appear
in generated text. It was redesignated exploratory before any generation run
(amendment 003) because the recovery population is 15 products of 400. At that
size only effects of d = 0.78 or larger are detectable, so a test would be
uninformative either way.

This produces the descriptive figures Results section 4.3 needs. No inferential
test is performed and no p-value is reported.

The recovery population is products carrying a fabric type and NO asserted
material, so the material in the graph exists only because
mpkg:hasFabricType is a subproperty of mpkg:hasNormalizedMaterial. If a model
names that material, it can only have come from the graph, from the image, or
from a guess.

That last possibility is the reason this is descriptive. C1 usage is reported
precisely so the reader can see the base rate: a model that names the material
without being told is inferring it from the image or from the product name, not
using the graph.

CPU only, seconds to run. Requires scores.csv.

Output: rq3_recovery_summary.json
"""

import csv
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

if not os.path.exists("scores.csv"):
    sys.exit("scores.csv not found. Run build_11b_score.py first.")

rows = list(csv.DictReader(open("scores.csv")))
print("=" * 70)
print("RQ3: REASONING-RECOVERED ATTRIBUTE USAGE (descriptive)")
print("=" * 70)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


recovery_items = {r["item_id"] for r in rows
                  if num(r.get("n_recovered_available")) and
                  num(r["n_recovered_available"]) > 0}
print(f"\n  recovery population: {len(recovery_items)} products")
if not recovery_items:
    sys.exit("  no products carry a recovered attribute; nothing to report")

by = defaultdict(list)
for r in rows:
    if r["item_id"] in recovery_items:
        by[(r["model"], r["condition"])].append(r)

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "recovery_population": len(recovery_items),
    "note": ("Descriptive only, per amendment 003. n = 15 supports no "
             "inferential test. C1 is reported as the base rate: a model "
             "naming the material without being told is inferring it from the "
             "image or the product name, not using the graph."),
    "by_condition": {},
}

print(f"\n  {'model':14s} {'condition':16s} {'n':>4s} {'used':>6s} "
      f"{'avail':>6s} {'rate':>7s} {'prod%':>7s}")
print("  " + "-" * 62)

for k in sorted(by):
    v = by[k]
    for strategy in ("strict", "lenient"):
        used = sum(num(x.get(f"n_recovered_used_{strategy}")) or 0 for x in v)
        avail = sum(num(x.get("n_recovered_available")) or 0 for x in v)
        prods = sum(1 for x in v
                    if (num(x.get(f"n_recovered_used_{strategy}")) or 0) > 0)
        entry = {
            "n_products": len(v),
            "recovered_attributes_available": int(avail),
            "recovered_attributes_used": int(used),
            "usage_rate": round(used / avail, 4) if avail else None,
            "products_using_at_least_one": prods,
            "product_rate": round(prods / len(v), 4) if v else None,
        }
        report["by_condition"][f"{k[0]}|{k[1]}|{strategy}"] = entry
        if strategy == "strict":
            print(f"  {k[0]:14s} {k[1]:16s} {len(v):4d} {int(used):6d} "
                  f"{int(avail):6d} "
                  f"{(used/avail if avail else 0):7.3f} "
                  f"{(prods/len(v) if v else 0):7.1%}")

# The comparison Results 4.3 reports: C3 against C2, and against the C1 base rate.
print("\n" + "=" * 70)
print("READING")
print("=" * 70)
for model in sorted({k[0] for k in by}):
    c1 = report["by_condition"].get(f"{model}|C1_prompt_only|strict", {})
    c2 = report["by_condition"].get(f"{model}|C2_flat|strict", {})
    c3 = report["by_condition"].get(f"{model}|C3_kg_grounded|strict", {})
    if not (c1 and c2 and c3):
        continue
    print(f"\n  {model}")
    print(f"    C1 base rate (no data given) : {c1['usage_rate']}")
    print(f"    C2 flat                       : {c2['usage_rate']}")
    print(f"    C3 graph                      : {c3['usage_rate']}")
    report.setdefault("readings", {})[model] = {
        "c1_base_rate": c1["usage_rate"],
        "c2": c2["usage_rate"],
        "c3": c3["usage_rate"],
    }
    if c3["usage_rate"] is not None and c1["usage_rate"] is not None:
        if c3["usage_rate"] <= c1["usage_rate"]:
            print("    C3 does not exceed the ungrounded base rate. The "
                  "recovered")
            print("    attribute cannot be shown to come from the graph.")
        elif c2["usage_rate"] is not None and \
                abs(c3["usage_rate"] - c2["usage_rate"]) < 0.05:
            print("    C3 matches C2. Note that C2 does NOT contain the")
            print("    recovered material, so any C2 usage is inference from")
            print("    the image or the fabric-type line.")

json.dump(report, open("rq3_recovery_summary.json", "w"), indent=2, default=str)
print("\n  written: rq3_recovery_summary.json")
print("\n  These are the figures for Results section 4.3. They are reported")
print("  with the population size and no inferential test.")
