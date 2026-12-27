"""
Diagnostic: how much does C3 actually differ from C2?

Why this matters now
--------------------
Median prompt length is 779 characters for C2 and 792 for C3, a 1.7% gap.
SmolVLM output is essentially identical between them: median 276 vs 284
characters, mean 344.9 vs 344.3. Meanwhile C1 sits at median 48, so grounding
clearly works; what is unclear is whether STRUCTURED grounding differs from
FLAT grounding at all on most products.

H1 and H2 test exactly that contrast. If the two prompts are identical or
near-identical for most of the sample, then most products contribute a null
comparison by construction, and no sample size fixes that. Better to know
before spending 2,472 more generations.

What is measured
----------------
For every sampled product, both prompts are rebuilt exactly as
build_10_generate.py builds them, then compared:

  - identical after whitespace normalisation?
  - which FACTS does C3 add that C2 lacks, and vice versa?
  - which products get something from the graph that the flat record cannot
    supply: a normalised colour, a recovered material, a parent category?

The last group is the population where the hypotheses can actually be tested.
Its size is the number that matters.

CPU only. No GPU, no downloads. Requires sample_400.json and mpkg-kg.ttl.

Output: prompt_difference_report.json
"""

import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

from rdflib import Graph, Namespace
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
GR = Namespace("http://purl.org/goodrelations/v1#")
D = Namespace("https://w3id.org/mpkg/data/")

for f in ("sample_400.json", "mpkg-kg.ttl"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")

with open("sample_400.json") as fh:
    sample = json.load(fh)
g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def en(field):
    return [it["value"] for it in (field or [])
            if isinstance(it, dict)
            and str(it.get("language_tag", "")).startswith("en_US")
            and it.get("value")]


def label(node):
    for l in g.objects(node, SKOS.prefLabel):
        return str(l)
    for l in g.objects(node, SDO.name):
        return str(l)
    return str(node).rsplit("/", 1)[-1]


# --- rebuilt verbatim from build_10_generate.py ----------------------------
def flat_metadata(rec):
    lines = []
    for key, lab in (("item_name", "Name"), ("brand", "Brand")):
        v = en(rec.get(key)) or [x.get("value") for x in (rec.get(key) or [])
                                 if isinstance(x, dict) and x.get("value")]
        if v:
            lines.append(f"{lab}: {v[0]}")
    pt = (rec.get("product_type") or [{}])[0]
    if isinstance(pt, dict) and pt.get("value"):
        lines.append(f"Product type: {pt['value']}")
    for key, lab in (("color", "Color"), ("material", "Material"),
                     ("style", "Style"), ("fabric_type", "Fabric"),
                     ("pattern", "Pattern"), ("item_shape", "Shape"),
                     ("finish_type", "Finish")):
        v = en(rec.get(key))
        if v:
            lines.append(f"{lab}: {v[0]}")
    dims = rec.get("item_dimensions") or {}
    if isinstance(dims, dict):
        for k in ("height", "width", "length"):
            e = dims.get(k)
            if isinstance(e, dict):
                nv = e.get("normalized_value") or {}
                val, unit = nv.get("value", e.get("value")), nv.get("unit", e.get("unit"))
                if val is not None:
                    lines.append(f"{k.capitalize()}: {val} {unit or ''}".strip())
    w = rec.get("item_weight")
    if isinstance(w, list) and w and isinstance(w[0], dict):
        nv = w[0].get("normalized_value") or {}
        val, unit = nv.get("value", w[0].get("value")), nv.get("unit", w[0].get("unit"))
        if val is not None:
            lines.append(f"Weight: {val} {unit or ''}".strip())
    for bp in en(rec.get("bullet_point"))[:6]:
        lines.append(f"- {bp}")
    return "\n".join(lines)


def kg_grounded(item_id, rec):
    prod = D[f"product/{item_id}"]
    lines = []
    for o in g.objects(prod, SDO.name):
        lines.append(f"Name: {o}")
        break
    for o in g.objects(prod, SDO.brand):
        lines.append(f"Brand: {label(o)}")
        break
    for t in g.objects(prod, MPKG.hasProductType):
        parents = [label(p) for p in g.objects(t, SKOS.broader)]
        lines.append(f"Product type: {label(t)}"
                     + (f" (category: {parents[0]})" if parents else ""))
        break
    cols = sorted({label(c) for c in g.objects(prod, MPKG.hasNormalizedColor)})
    if cols:
        lines.append(f"Colour (normalised): {', '.join(cols)}")
    asserted_mat = {str(o).strip().lower() for o in g.objects(prod, SDO.material)}
    fabric = {label(o) for o in g.objects(prod, MPKG.hasFabricType)}
    for m in sorted({label(o) for o in g.objects(prod, MPKG.hasNormalizedMaterial)}):
        if m.lower() in asserted_mat:
            lines.append(f"Material: {m}")
        elif m in fabric:
            lines.append(f"Material: {m} (derived from fabric type)")
        else:
            lines.append(f"Material: {m}")
    for prop, name in ((SDO.height, "Height"), (SDO.width, "Width"),
                       (SDO.depth, "Depth"), (SDO.weight, "Weight")):
        for q in g.objects(prod, prop):
            vals = list(g.objects(q, SDO.value))
            units = [str(u) for u in g.objects(q, GR.hasUnitOfMeasurement)]
            if vals:
                lines.append(f"{name}: {vals[0]} {units[0] if units else ''}".strip())
            break
    for bp in en(rec.get("bullet_point"))[:6]:
        lines.append(f"- {bp}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
section("1. COMPARE PROMPTS")


def norm(s):
    return re.sub(r"\s+", " ", s.strip().lower())


def facts(s):
    return {norm(l) for l in s.split("\n") if l.strip()}


identical = 0
diffs = []
added_kinds = Counter()
removed_kinds = Counter()

for iid, rec in sample.items():
    c2, c3 = flat_metadata(rec), kg_grounded(iid, rec)
    f2, f3 = facts(c2), facts(c3)
    only3, only2 = f3 - f2, f2 - f3
    if norm(c2) == norm(c3):
        identical += 1
    diffs.append({
        "item_id": iid,
        "identical": norm(c2) == norm(c3),
        "n_added": len(only3),
        "n_removed": len(only2),
        "added": sorted(only3)[:6],
        "removed": sorted(only2)[:6],
    })
    for line in only3:
        added_kinds[line.split(":")[0][:28]] += 1
    for line in only2:
        removed_kinds[line.split(":")[0][:28]] += 1

n = len(sample)
print(f"  products                       : {n}")
print(f"  prompts identical after norm   : {identical} ({identical/n:.1%})")
print(f"  prompts differing              : {n-identical} ({(n-identical)/n:.1%})")

print("\n  lines PRESENT IN C3, ABSENT IN C2 (what the graph adds):")
for k, c in added_kinds.most_common(12):
    print(f"    {c:5d}  {k}")
print("\n  lines PRESENT IN C2, ABSENT IN C3 (what flattening keeps):")
for k, c in removed_kinds.most_common(12):
    print(f"    {c:5d}  {k}")


# ---------------------------------------------------------------------------
section("2. WHERE THE GRAPH ADDS SOMETHING FLAT DATA CANNOT")

products = set(g.subjects(RDF.type, MPKG.Product))
has_norm_colour = {str(s).rsplit("/", 1)[-1]
                   for s in g.subjects(MPKG.hasNormalizedColor, None)
                   if s in products}
has_fabric = {s for s in g.subjects(MPKG.hasFabricType, None) if s in products}
has_asserted_mat = {s for s in g.subjects(SDO.material, None) if s in products}
recovered = {str(s).rsplit("/", 1)[-1] for s in (has_fabric - has_asserted_mat)}
has_parent = set()
for iid in sample:
    prod = D[f"product/{iid}"]
    for t in g.objects(prod, MPKG.hasProductType):
        if list(g.objects(t, SKOS.broader)):
            has_parent.add(iid)
        break

# Colour is only a real addition when the raw string differs from canonical.
colour_translated = set()
for iid, rec in sample.items():
    raw = {str(v).strip().lower() for v in en(rec.get("color"))}
    canon = {label(c).strip().lower()
             for c in g.objects(D[f"product/{iid}"], MPKG.hasNormalizedColor)}
    if canon and not canon.issubset(raw):
        colour_translated.add(iid)

testable = colour_translated | recovered | has_parent
report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "n_products": n,
    "prompts_identical": identical,
    "prompts_differing": n - identical,
    "graph_contributions": {
        "normalised_colour_any": len(has_norm_colour),
        "normalised_colour_differs_from_raw": len(colour_translated),
        "material_recovered_from_fabric": len(recovered),
        "parent_category_available": len(has_parent),
        "union_testable": len(testable),
        "union_testable_rate": round(len(testable) / n, 4),
    },
    "lines_added_by_graph": dict(added_kinds.most_common(20)),
    "lines_lost_by_graph": dict(removed_kinds.most_common(20)),
    "examples": [d for d in diffs if not d["identical"]][:8],
}

gc = report["graph_contributions"]
print(f"  normalised colour present            : {gc['normalised_colour_any']}")
print(f"  ...and differs from the raw string   : "
      f"{gc['normalised_colour_differs_from_raw']}")
print(f"  material recovered from fabric type  : "
      f"{gc['material_recovered_from_fabric']}")
print(f"  parent category available            : {gc['parent_category_available']}")
print(f"\n  UNION, products where the graph supplies something the flat")
print(f"  record cannot: {len(testable)} of {n} ({len(testable)/n:.1%})")


# ---------------------------------------------------------------------------
section("3. WHAT THIS MEANS")

rate = len(testable) / n
if identical / n > 0.5:
    print(f"  Over half the prompts are IDENTICAL. The structured-versus-flat")
    print(f"  contrast is largely vacuous on this sample. H1 and H2 would be")
    print(f"  testing a difference that mostly does not exist, and no sample")
    print(f"  size repairs that.")
elif rate < 0.3:
    print(f"  The graph adds something on only {rate:.0%} of products.")
    print(f"  Report the contrast BOTH over the full sample and over this")
    print(f"  subset, and preregister the subset analysis by amendment before")
    print(f"  any further generation. A null over the full sample would be")
    print(f"  driven by products where the conditions are identical.")
else:
    print(f"  The graph contributes on {rate:.0%} of products. The contrast has")
    print(f"  real purchase and the full-sample analysis is meaningful.")

print("\n  Note: prompt difference is not the outcome. These figures bound")
print("  what the experiment CAN detect; they do not predict the result.")

with open("prompt_difference_report.json", "w") as fh:
    json.dump(report, fh, indent=2, ensure_ascii=False, default=str)
print("\n  written: prompt_difference_report.json")
