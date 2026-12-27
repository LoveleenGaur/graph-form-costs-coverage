"""
Diagnose the 61 preflight failures.

The preflight in build_10b_generate.py refuses to run because C3 omits a value
C2 supplies for 61 of 400 products. Before changing anything, we need to know
which of those are genuine information loss and which are artifacts of
comparing value strings literally.

Three hypotheses, each testable:

  A. SPLIT. C2 has "aluminum/ steel" as one value; C3 has "aluminum" and
     "steel" as two lines. No information is lost; the comparison is wrong.

  B. PRECISION. C2 has "100% cotton"; C3 has "cotton". The composition
     proportion IS lost. Real, and a decision is required: either keep the raw
     string alongside the normalised concept, or accept the loss and record it.

  C. MISSING TRIPLE. C2 has a weight or dimension that C3 lacks entirely,
     meaning the graph has no such triple for that product. Real, and a bug in
     population or in the C3 builder.

This prints the full C2 and C3 prompt for a sample of failures and classifies
every failure so the fix addresses the right cause.

CPU only. Requires sample_400.json and mpkg-kg.ttl.

Output: preflight_diagnosis.json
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
sample = json.load(open("sample_400.json"))
g = Graph(); g.parse("mpkg-kg.ttl", format="turtle")


def en(f_):
    return [it["value"] for it in (f_ or [])
            if isinstance(it, dict)
            and str(it.get("language_tag", "")).startswith("en_US")
            and it.get("value")]


def label(n):
    for l in g.objects(n, SKOS.prefLabel):
        return str(l)
    for l in g.objects(n, SDO.name):
        return str(l)
    return str(n).rsplit("/", 1)[-1]


def assertions(iid):
    out = defaultdict(list)
    for a in g.objects(D[f"product/{iid}"], SDO.additionalProperty):
        n = [str(x) for x in g.objects(a, SDO.name)]
        v = [str(x) for x in g.objects(a, SDO.value)]
        if n and v:
            out[n[0]].append(v[0])
    return out


# --- prompt builders, copied verbatim from build_10b -----------------------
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


def kg_grounded(iid, rec):
    prod = D[f"product/{iid}"]
    ass = assertions(iid)
    lines = []
    for o in g.objects(prod, SDO.name):
        lines.append(f"Name: {o}"); break
    for o in g.objects(prod, SDO.brand):
        lines.append(f"Brand: {label(o)}"); break
    for t in g.objects(prod, MPKG.hasProductType):
        parents = [label(p) for p in g.objects(t, SKOS.broader)]
        lines.append(f"Product type: {label(t)}"
                     + (f" (category: {parents[0]})" if parents else "")); break
    cols = sorted({label(c) for c in g.objects(prod, MPKG.hasNormalizedColor)})
    raw_cols = en(rec.get("color"))
    if cols:
        lines.append(f"Colour (normalised): {', '.join(cols)}")
        if raw_cols and raw_cols[0].strip().lower() not in {c.lower() for c in cols}:
            lines.append(f"Colour (as listed): {raw_cols[0]}")
    elif raw_cols:
        lines.append(f"Colour: {raw_cols[0]}")
    asserted_mat = {str(o).strip().lower() for o in g.objects(prod, SDO.material)}
    fabric = {label(o) for o in g.objects(prod, MPKG.hasFabricType)}
    norm_mats = sorted({label(o) for o in g.objects(prod, MPKG.hasNormalizedMaterial)})
    if norm_mats:
        for m in norm_mats:
            suffix = (" (derived from fabric type)"
                      if (m in fabric and m.lower() not in asserted_mat) else "")
            lines.append(f"Material: {m}{suffix}")
    raw_mat = en(rec.get("material"))
    if raw_mat and not norm_mats:
        lines.append(f"Material: {raw_mat[0]}")
    raw_fab = en(rec.get("fabric_type"))
    if raw_fab and not fabric:
        lines.append(f"Fabric: {raw_fab[0]}")
    for field, lab in (("style", "Style"), ("pattern", "Pattern"),
                       ("item_shape", "Shape"), ("finish_type", "Finish")):
        vals = ass.get(field) or en(rec.get(field))
        if vals:
            lines.append(f"{lab}: {vals[0]}")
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


def values_of(prompt):
    out = set()
    for line in prompt.split("\n"):
        line = line.strip()
        if not line or line.startswith("-"):
            continue
        v = line.split(":", 1)[1] if ":" in line else line
        v = re.sub(r"\s+", " ", v.strip().lower())
        v = re.sub(r"\s*\(category:[^)]*\)", "", v)
        if v:
            out.add(v)
    return out


# ---------------------------------------------------------------------------
print("=" * 70)
print("PREFLIGHT DIAGNOSIS")
print("=" * 70)

TOKEN = re.compile(r"[a-z0-9.]+")
kinds = Counter()
detail = []

for iid, rec in sample.items():
    c2, c3 = flat_metadata(rec), kg_grounded(iid, rec)
    v2, v3 = values_of(c2), values_of(c3)
    lost = v2 - v3
    if not lost:
        continue
    all3_tokens = set()
    for v in v3:
        all3_tokens |= set(TOKEN.findall(v))
    for l in sorted(lost):
        toks = set(TOKEN.findall(l))
        content = {t for t in toks if len(t) > 2 or re.match(r"^[\d.]+$", t)}
        if content and content <= all3_tokens:
            kind = "A_split_or_reorder"
        elif "%" in l:
            # A percentage contains digits but the loss is compositional
            # precision, not a missing measurement. Checked before the
            # numeric branch or "100% cotton" is misclassified.
            kind = "B_precision_lost"
        elif re.search(r"\d", l) and not any(
                t in all3_tokens for t in toks if re.match(r"^[\d.]+$", t)):
            kind = "C_missing_number"
        elif re.search(r"[/,]", l):
            kind = "B_precision_lost"
        else:
            kind = "D_other"
        kinds[kind] += 1
        detail.append({"item_id": iid, "lost_value": l, "kind": kind})

print(f"\n  total lost values: {sum(kinds.values())}")
for k, n in kinds.most_common():
    print(f"    {n:4d}  {k}")

print("\n" + "=" * 70)
print("EXAMPLES BY KIND")
print("=" * 70)
by_kind = defaultdict(list)
for d in detail:
    by_kind[d["kind"]].append(d)

for kind in sorted(by_kind):
    print(f"\n--- {kind} ---")
    for d in by_kind[kind][:3]:
        iid = d["item_id"]
        print(f"\n  {iid}  lost: {d['lost_value']!r}")
        c2v = sorted(values_of(flat_metadata(sample[iid])))
        c3v = sorted(values_of(kg_grounded(iid, sample[iid])))
        print(f"    C2 values: {c2v[:8]}")
        print(f"    C3 values: {c3v[:8]}")

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "total_lost_values": sum(kinds.values()),
    "products_affected": len({d["item_id"] for d in detail}),
    "by_kind": dict(kinds),
    "kind_meanings": {
        "A_split_or_reorder": "all content tokens appear somewhere in C3; no "
                              "information lost, the comparison is too literal",
        "B_precision_lost": "composition or compound string simplified by "
                            "normalisation; real loss, decision required",
        "C_missing_number": "a numeric value in C2 has no counterpart in C3; "
                            "the graph likely lacks the triple",
        "D_other": "needs manual inspection",
    },
    "detail": detail,
}
json.dump(report, open("preflight_diagnosis.json", "w"), indent=2, default=str)
print("\n  written: preflight_diagnosis.json")
print("\n  A means fix the comparison. B and C mean fix the C3 builder or")
print("  accept and record the loss. Do not relax the preflight for B or C.")
