"""
Coverage audit: recompute coverage from the graph, not from counters.

Why this exists
---------------
build_06 accumulated counters while populating and divided each by the product
count, labelling the result "rate". That is correct for one-value-per-product
fields and wrong for value-level fields, where a single product contributes
many increments. The reported numbers included:

    bullet_point_values   2022  ->  "rate" 5.055
    item_keywords_values 18613  ->  "rate" 46.53
    color_normalized       361  ->  "rate" 0.9025

The last is the dangerous one. Read as a rate it says 90% of products have a
normalised colour. It does not. Colour entries are language-tagged, so one
product with en_US, de_DE and zh_CN colour entries contributes three
increments, all pointing at the same concept. field_structures.json puts colour
at 47.5% fill, so product-level coverage cannot exceed that.

This script asks the graph directly: for each property, how many DISTINCT
products carry at least one value. Those are the figures for the manuscript.
It also reports occurrence counts separately, clearly labelled, so the
distinction is visible rather than collapsed.

Requires mpkg-kg.ttl. Read-only; changes nothing.

Output: coverage_audit.json
"""

import json
import os
import sys
from datetime import datetime, timezone

from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")

if not os.path.exists("mpkg-kg.ttl"):
    sys.exit("mpkg-kg.ttl not found. Run build_06_populate.py first.")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")
products = set(g.subjects(RDF.type, MPKG.Product))
n = len(products)

print("=" * 70)
print(f"COVERAGE AUDIT  ({len(g)} triples, {n} products)")
print("=" * 70)

# (label, property, direct-from-product?)
PROPS = [
    ("item name",              SDO.name),
    ("brand",                  SDO.brand),
    ("product type",           MPKG.hasProductType),
    ("schema category text",   SDO.category),
    ("primary image",          MPKG.hasPrimaryImage),
    ("any image",              SDO.image),
    ("description (bullets)",  SDO.description),
    ("keywords",               SDO.keywords),
    ("colour surface string",  SDO.color),
    ("colour normalised",      MPKG.hasNormalizedColor),
    ("material surface",       SDO.material),
    ("material normalised",    MPKG.hasNormalizedMaterial),
    ("fabric type",            MPKG.hasFabricType),
    ("height",                 SDO.height),
    ("width",                  SDO.width),
    ("depth (from length)",    SDO.depth),
    ("weight",                 SDO.weight),
    ("attribute assertions",   SDO.additionalProperty),
    ("retained listing",       MPKG.retainedListing),
    ("discarded listing",      MPKG.discardedListing),
    ("review",                 SDO.review),
]

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "n_products": n,
    "n_triples": len(g),
    "note": (
        "product_coverage is the number of DISTINCT products carrying at least "
        "one value; this is the figure to cite. occurrences is the raw triple "
        "count and is NOT a rate."
    ),
    "properties": {},
}

print(f"\n{'property':26s} {'products':>9s} {'coverage':>9s} {'occurrences':>12s} {'per product':>12s}")
print("-" * 74)
for label, prop in PROPS:
    subs = {s for s in g.subjects(prop, None) if s in products}
    occ = sum(1 for s, o in g.subject_objects(prop) if s in products)
    cov = len(subs) / n if n else 0
    report["properties"][label] = {
        "iri": str(prop),
        "product_coverage_n": len(subs),
        "product_coverage_rate": round(cov, 4),
        "occurrences": occ,
        "occurrences_per_covered_product": round(occ / len(subs), 2) if subs else 0,
    }
    print(f"{label:26s} {len(subs):9d} {cov:8.1%} {occ:12d} "
          f"{(occ/len(subs) if subs else 0):12.2f}")

# --- the specific correction -------------------------------------------
print("\n" + "=" * 70)
print("CORRECTION TO population_report.json")
print("=" * 70)
cn = report["properties"]["colour normalised"]
print(f"  colour normalised, reported as 'rate' 0.9025 in population_report")
print(f"  actual product coverage: {cn['product_coverage_n']} of {n} "
      f"({cn['product_coverage_rate']:.1%})")
print(f"  the 361 figure was {cn['occurrences']} occurrences across "
      f"language-tagged entries")
report["correction"] = {
    "field": "color_normalized",
    "population_report_value": 0.9025,
    "population_report_meaning": "occurrences divided by product count",
    "correct_product_coverage": cn["product_coverage_rate"],
    "correct_product_count": cn["product_coverage_n"],
}

# --- H4 recovery, recomputed from the graph -----------------------------
print("\n" + "=" * 70)
print("H4 RECOVERY, RECOMPUTED")
print("=" * 70)
has_fabric = {s for s in g.subjects(MPKG.hasFabricType, None) if s in products}
has_material_asserted = {s for s in g.subjects(SDO.material, None) if s in products}
recovery = has_fabric - has_material_asserted
inferred_links = sum(
    1 for s, o in g.subject_objects(MPKG.hasFabricType)
    if s in products and (s, MPKG.hasNormalizedMaterial, o) in g
)
report["h4"] = {
    "products_with_fabric_type": len(has_fabric),
    "products_with_asserted_material": len(has_material_asserted),
    "recovery_population": len(recovery),
    "inferred_material_links": inferred_links,
    "note": (
        "recovery_population is the H4 figure. inferred_material_links counts "
        "every fabric-derived material link including products that already "
        "asserted a material, and is NOT the recovery figure."
    ),
}
print(f"  products with fabric type          : {len(has_fabric)}")
print(f"  of those, already assert a material: "
      f"{len(has_fabric & has_material_asserted)}")
print(f"  RECOVERY POPULATION (H4)           : {len(recovery)}")
print(f"  fabric-derived material links      : {inferred_links} "
      f"(not the H4 figure)")

if len(recovery) < 30:
    print(f"\n  {len(recovery)} is below 30. Protocol v1.1 section 14 requires")
    print("  H4 to be redesignated exploratory by amendment BEFORE any")
    print("  generation run.")

with open("coverage_audit.json", "w") as fh:
    json.dump(report, fh, indent=2, default=str)
print("\n  written: coverage_audit.json")
