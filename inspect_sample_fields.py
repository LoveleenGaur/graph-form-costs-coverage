"""
Phase 4b (pre-step): field structure inspection.

The populator must map ABO fields onto the ontology: node into a skos:broader
hierarchy, item_dimensions and item_weight into sdo:QuantitativeValue with
gr:hasUnitOfMeasurement, color into a surface string plus a normalised concept.

I have not seen the real structure of node, item_dimensions, item_weight or
item_keywords, only the README's description of color. Writing a mapper against
an assumed shape is how data gets silently dropped. This dumps the actual
structures from the drawn sample so the mapper is written against fact.

Runs in seconds. No downloads. Requires sample_400.json from build_05_sample.py.

Output: field_structures.json
"""

import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

SAMPLE = "sample_400.json"
FIELDS = [
    "node", "item_dimensions", "item_weight", "color", "item_keywords",
    "material", "style", "fabric_type", "pattern", "model_number",
    "model_name", "bullet_point", "brand", "item_name", "product_type",
    "main_image_id", "other_image_id", "color_code", "item_shape",
    "finish_type", "spin_id", "3dmodel_id", "product_description",
]

if not os.path.exists(SAMPLE):
    sys.exit(f"{SAMPLE} not found. Run build_05_sample.py first.")

with open(SAMPLE) as fh:
    sample = json.load(fh)

print(f"inspecting {len(sample)} sampled products\n")

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "n_products": len(sample),
    "fields": {},
}


def shape(v, depth=0):
    """A compact, recursive description of a value's structure."""
    if depth > 4:
        return "..."
    if isinstance(v, dict):
        return {k: shape(val, depth + 1) for k, val in sorted(v.items())}
    if isinstance(v, list):
        if not v:
            return "[]"
        return [shape(v[0], depth + 1)]
    return type(v).__name__


def keyset(v):
    """Sorted key tuple for dicts, so variant shapes can be counted."""
    if isinstance(v, dict):
        return tuple(sorted(v.keys()))
    if isinstance(v, list) and v and isinstance(v[0], dict):
        return tuple(sorted(v[0].keys()))
    return (type(v).__name__,)


for field in FIELDS:
    present = [r[field] for r in sample.values() if field in r and r[field] not in (None, [], "")]
    entry = {
        "present_in": len(present),
        "fill_rate": round(len(present) / len(sample), 4) if sample else 0,
    }

    if not present:
        entry["note"] = "absent in this sample"
        report["fields"][field] = entry
        print(f"{field:22s} {entry['fill_rate']:6.1%}  (absent)")
        continue

    # Distinct structural variants, so an unexpected shape cannot hide.
    variants = Counter(keyset(v) for v in present)
    entry["structural_variants"] = {
        " | ".join(k): n for k, n in variants.most_common()
    }
    entry["example_shape"] = shape(present[0])

    # Two or three real values, truncated.
    examples = []
    for v in present[:3]:
        s = json.dumps(v, ensure_ascii=False)
        examples.append(s[:400] + ("..." if len(s) > 400 else ""))
    entry["examples"] = examples

    # Language tags, which drive the en_US filtering in the mapper.
    langs = Counter()
    for v in present:
        if isinstance(v, list):
            for item in v:
                if isinstance(item, dict) and "language_tag" in item:
                    langs[item["language_tag"]] += 1
    if langs:
        entry["language_tags"] = dict(langs.most_common(8))

    # Units, wherever they appear, for the QuantitativeValue mapping.
    units = Counter()

    def find_units(o):
        if isinstance(o, dict):
            for k, val in o.items():
                if k in ("unit", "units", "unit_of_measure"):
                    units[str(val)] += 1
                else:
                    find_units(val)
        elif isinstance(o, list):
            for item in o:
                find_units(item)

    for v in present:
        find_units(v)
    if units:
        entry["units_observed"] = dict(units.most_common(12))

    report["fields"][field] = entry

    print(f"{field:22s} {entry['fill_rate']:6.1%}  "
          f"{len(variants)} structural variant(s)")
    for k, n in variants.most_common(3):
        print(f"    {n:4d}x  keys: {', '.join(k)}")
    if units:
        print(f"    units: {', '.join(list(units)[:8])}")
    print(f"    e.g. {examples[0][:200]}")
    print()


# ---------------------------------------------------------------------------
# The category hierarchy is the piece I most need to see. ABO 'node' is
# supposed to carry the browse-node path that CQ4 turns into skos:broader.
# ---------------------------------------------------------------------------
print("=" * 70)
print("CATEGORY PATHS (node), the input to the skos:broader hierarchy")
print("=" * 70)

paths = []
for r in sample.values():
    for n in (r.get("node") or []):
        if isinstance(n, dict):
            paths.append(n)

report["node_detail"] = {
    "total_node_entries": len(paths),
    "keys_seen": {
        " | ".join(k): n
        for k, n in Counter(tuple(sorted(p.keys())) for p in paths).most_common()
    },
    "examples": [json.dumps(p, ensure_ascii=False)[:300] for p in paths[:6]],
}
print(f"  {len(paths)} node entries across the sample")
for k, n in Counter(tuple(sorted(p.keys())) for p in paths).most_common():
    print(f"    {n:5d}x  keys: {', '.join(k)}")
for p in paths[:5]:
    print(f"    {json.dumps(p, ensure_ascii=False)[:260]}")

with open("field_structures.json", "w") as fh:
    json.dump(report, fh, indent=2, ensure_ascii=False, default=str)
print("\n  written: field_structures.json")
