"""
Normalisation quality audit.

Why this exists
---------------
The RQ2 feasibility check dumped our normalised vocabulary and it does not look
normalised:

  colours   : amarelo, amarillo, azul, bege, beige, blanco, blau, blue,
              branco, braun, brown, cinza, dourado, gold ...
  materials : "100% cotton", "60% cotton, 30% nylon, 10% wool",
              "95% plastic, 5% metal", "100% leather upper", "aluminum/ steel"

Two apparent defects, both introduced in build_06_populate.py:

  1. mpkg:NormalizedMaterial is minted directly from the English `material`
     surface string. No normalisation is applied at all, so composition
     strings become concepts.
  2. mpkg:NormalizedColor is minted from ABO `standardized_values`, but those
     appear to be language-specific, so "blue", "azul" and "blau" are three
     concepts rather than one.

If so, the ontology's normalisation claim is weaker than its vocabulary names
imply, and CQ5, CQ6 and CQ7 are answering a shallower question than stated.

This measures the actual merging power. It changes nothing; it reports.

The test for real normalisation: how many distinct SURFACE strings collapse
onto each concept. A merge factor near 1.0 means the concepts are just
relabelled surface strings.

Requires mpkg-kg.ttl. Output: normalisation_audit.json
"""

import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone

from rdflib import Graph, Namespace
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")

if not os.path.exists("mpkg-kg.ttl"):
    sys.exit("mpkg-kg.ttl not found.")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")

print("=" * 70)
print("NORMALISATION AUDIT")
print("=" * 70)

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "colour": {},
    "material": {},
}


# ---------------------------------------------------------------------------
# Colour: do surface strings actually collapse onto concepts?
# ---------------------------------------------------------------------------
print("\n--- COLOUR ---")

concept_to_surfaces = defaultdict(set)
products_with_colour = set()
for prod, concept in g.subject_objects(MPKG.hasNormalizedColor):
    products_with_colour.add(prod)
    for surf in g.objects(prod, SDO.color):
        concept_to_surfaces[concept].add(str(surf).strip().lower())

colour_concepts = set(g.subjects(RDF.type, MPKG.NormalizedColor))
all_surfaces = {str(o).strip().lower() for o in g.objects(None, SDO.color)}

merge = {c: len(s) for c, s in concept_to_surfaces.items() if s}
mean_merge = sum(merge.values()) / len(merge) if merge else 0

labels = {}
for c in colour_concepts:
    for l in g.objects(c, SKOS.prefLabel):
        labels[str(c)] = str(l)


def looks_english(s):
    """Crude but sufficient: flag obvious non-English colour terms."""
    NON_EN = {
        "amarelo", "amarillo", "azul", "bege", "blanco", "blau", "branco",
        "braun", "cinza", "dourado", "negro", "noir", "blanc", "rouge",
        "verde", "vermelho", "gelb", "grun", "grün", "rosso", "bianco",
        "nero", "schwarz", "weiss", "weiß", "zwart", "rood", "geel",
        "preto", "prata", "roxo", "morado", "marron", "marrón",
    }
    return s.strip().lower() not in NON_EN


non_english = sorted(v for v in labels.values() if not looks_english(v))

report["colour"] = {
    "concepts": len(colour_concepts),
    "distinct_surface_strings": len(all_surfaces),
    "products_with_normalised_colour": len(products_with_colour),
    "mean_surfaces_per_concept": round(mean_merge, 3),
    "concepts_with_multiple_surfaces": sum(1 for v in merge.values() if v > 1),
    "non_english_concept_labels": non_english,
    "n_non_english": len(non_english),
    "examples": {
        labels.get(str(c), str(c)): sorted(s)[:6]
        for c, s in list(concept_to_surfaces.items())[:10]
    },
}

print(f"  concepts                     : {len(colour_concepts)}")
print(f"  distinct surface strings     : {len(all_surfaces)}")
print(f"  mean surfaces per concept    : {mean_merge:.2f}")
print(f"  concepts merging 2+ surfaces : "
      f"{sum(1 for v in merge.values() if v > 1)} of {len(merge)}")
print(f"  non-English concept labels   : {len(non_english)}  {non_english[:10]}")
print("\n  sample concept -> surfaces:")
for c, s in list(concept_to_surfaces.items())[:6]:
    print(f"    {labels.get(str(c), '?'):20s} <- {sorted(s)[:4]}")


# ---------------------------------------------------------------------------
# Material: are the concepts atomic, or raw composition strings?
# ---------------------------------------------------------------------------
print("\n--- MATERIAL ---")

mat_concepts = set(g.subjects(RDF.type, MPKG.NormalizedMaterial))
mat_labels = []
for c in mat_concepts:
    for l in g.objects(c, SKOS.prefLabel):
        mat_labels.append(str(l))

COMPOSITE = re.compile(r"%|,|/|\band\b|\+", re.I)
composite = sorted(m for m in mat_labels if COMPOSITE.search(m))
atomic = sorted(m for m in mat_labels if not COMPOSITE.search(m))

mat_c2s = defaultdict(set)
for prod, concept in g.subject_objects(MPKG.hasNormalizedMaterial):
    for surf in g.objects(prod, SDO.material):
        mat_c2s[concept].add(str(surf).strip().lower())
mat_merge = {c: len(s) for c, s in mat_c2s.items() if s}
mat_mean = sum(mat_merge.values()) / len(mat_merge) if mat_merge else 0

report["material"] = {
    "concepts": len(mat_concepts),
    "mean_surfaces_per_concept": round(mat_mean, 3),
    "composite_labels": len(composite),
    "atomic_labels": len(atomic),
    "composite_rate": round(len(composite) / len(mat_labels), 4) if mat_labels else 0,
    "composite_examples": composite[:20],
    "atomic_examples": atomic[:20],
}

print(f"  concepts                  : {len(mat_concepts)}")
print(f"  mean surfaces per concept : {mat_mean:.2f}")
print(f"  composite labels          : {len(composite)} of {len(mat_labels)} "
      f"({len(composite)/max(len(mat_labels),1):.1%})")
print(f"    e.g. {composite[:5]}")
print(f"  atomic labels             : {len(atomic)}")
print(f"    e.g. {atomic[:8]}")


# ---------------------------------------------------------------------------
# Verdict
# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("VERDICT")
print("=" * 70)

colour_ok = mean_merge >= 1.3 and len(non_english) == 0
material_ok = mat_mean >= 1.3 and (len(composite) / max(len(mat_labels), 1)) < 0.10

report["verdict"] = {
    "colour_normalisation_effective": colour_ok,
    "material_normalisation_effective": material_ok,
    "criteria": {
        "mean_surfaces_per_concept": ">= 1.3",
        "colour_non_english_labels": "0",
        "material_composite_label_rate": "< 0.10",
    },
}

print(f"  colour normalisation effective  : {colour_ok}")
print(f"  material normalisation effective: {material_ok}")

if not (colour_ok and material_ok):
    print("\n  The concepts are largely relabelled surface strings. Two honest")
    print("  responses, and the choice belongs in the protocol either way:")
    print()
    print("  A. Rename and restate. Drop the word 'normalised' from the")
    print("     ontology terms and the manuscript, describe them as typed")
    print("     attribute concepts, and report the observed merge factor.")
    print("     Cheap, honest, and weakens the interoperability story.")
    print()
    print("  B. Implement real normalisation. Map colour terms across")
    print("     languages to a shared concept and parse composition strings")
    print("     into constituent materials. More work, restores the claim,")
    print("     and must be applied before any generation run so that C3 is")
    print("     grounded in the normalised graph rather than this one.")
    print()
    print("  Doing neither and keeping the term 'normalised' would misdescribe")
    print("  the artifact.")

with open("normalisation_audit.json", "w") as fh:
    json.dump(report, fh, indent=2, ensure_ascii=False, default=str)
print("\n  written: normalisation_audit.json")
