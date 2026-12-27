"""
Phase 4e: Real normalisation of colour and material concepts.

Why
---
audit_normalisation.py found that mpkg:NormalizedColor and
mpkg:NormalizedMaterial were relabelled surface strings:

  - nine concepts mean "black": black, cerna, Negro, Nero, Noir, Schwarz,
    Siyah, preto, zwart
  - "Gray " carries a trailing space
  - material mean merge factor 1.102, with 23.5% composition strings such as
    "Cover: 100% Cotton; Insert: 100% Cotton; Stuffing: 100% Polyester"
  - junk concepts: "No", "Fresh Weave Dune"

Also note: that audit's own merge figure (2.205) was inflated. It joined
surfaces to concepts at product level, producing a cross-product, because
build_06 never recorded which colour entry produced which standardized value.
This script reads sample_400.json directly so each colour entry is paired with
its OWN standardized values, and reports the corrected before-and-after.

Scope of the mapping
--------------------
Translations are merged; shades are NOT. "Noir" and "Schwarz" become black.
"navy" and "denim" stay distinct from "blue". Translation is a fact about
language; shade similarity is a judgment requiring a colour model we do not
have.

Both tables below are author-authored, exhaustive, printed to disk for the
manuscript appendix, and every term they fail to cover is reported rather than
silently dropped.

Inputs : sample_400.json, mpkg-kg.ttl
Outputs: mpkg-kg.ttl (updated), mpkg-kg-prenorm.ttl (backup),
         normalisation_report.json, colour_mapping.md, material_vocabulary.md
"""

import json
import os
import re
import shutil
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
D = Namespace("https://w3id.org/mpkg/data/")

# ---------------------------------------------------------------------------
# Authored table 1: colour translations. Merges languages, not shades.
# ---------------------------------------------------------------------------
COLOUR_TRANSLATIONS = {
    # black
    "negro": "black", "nero": "black", "noir": "black", "schwarz": "black",
    "preto": "black", "zwart": "black", "cerna": "black", "černá": "black",
    "siyah": "black", "musta": "black", "svart": "black", "czarny": "black",
    # white
    "blanco": "white", "branco": "white", "bianco": "white", "blanc": "white",
    "weiss": "white", "weiß": "white", "wit": "white", "beyaz": "white",
    "bialy": "white", "biały": "white", "vit": "white",
    # gray
    "gris": "gray", "grau": "gray", "grigio": "gray", "cinza": "gray",
    "grijs": "gray", "grey": "gray", "gri": "gray", "szary": "gray",
    # brown
    "braun": "brown", "marron": "brown", "marrón": "brown", "marrom": "brown",
    "bruin": "brown", "marrone": "brown", "kahverengi": "brown",
    "brązowy": "brown", "brun": "brown",
    # blue
    "azul": "blue", "blau": "blue", "bleu": "blue", "blauw": "blue",
    "blu": "blue", "mavi": "blue", "niebieski": "blue", "bla": "blue",
    # red
    "rojo": "red", "rosso": "red", "rouge": "red", "rot": "red",
    "vermelho": "red", "rood": "red", "kirmizi": "red", "kırmızı": "red",
    "czerwony": "red",
    # green
    "verde": "green", "grun": "green", "grün": "green", "vert": "green",
    "groen": "green", "yesil": "green", "yeşil": "green", "zielony": "green",
    # yellow
    "amarillo": "yellow", "amarelo": "yellow", "gelb": "yellow",
    "jaune": "yellow", "giallo": "yellow", "geel": "yellow",
    "sari": "yellow", "sarı": "yellow", "zolty": "yellow",
    # orange
    "naranja": "orange", "laranja": "orange", "arancione": "orange",
    "oranje": "orange", "turuncu": "orange",
    # pink
    "rosa": "pink", "rose": "pink", "roze": "pink", "pembe": "pink",
    "rozowy": "pink",
    # purple
    "morado": "purple", "roxo": "purple", "violett": "purple",
    "viola": "purple", "mor": "purple", "paars": "purple",
    # beige
    "bege": "beige", "beis": "beige",
    # gold / silver
    "dourado": "gold", "dorado": "gold", "oro": "gold", "or": "gold",
    "altin": "gold", "altın": "gold",
    "prata": "silver", "plata": "silver", "silber": "silver",
    "argent": "silver", "argento": "silver", "gumus": "silver",
    "zilver": "silver",
}

# Canonical English colours. A concept label not here and not translatable is
# reported as unmapped rather than forced into a bucket.
CANONICAL_COLOURS = {
    "black", "white", "gray", "brown", "blue", "red", "green", "yellow",
    "orange", "pink", "purple", "beige", "gold", "silver", "bronze", "tan",
    "ivory", "cream", "navy", "teal", "turquoise", "maroon", "burgundy",
    "olive", "khaki", "charcoal", "multi", "clear", "natural", "copper",
    "rose gold", "off-white", "chrome", "espresso", "walnut", "oak",
}

# ---------------------------------------------------------------------------
# Authored table 2: controlled material vocabulary.
# ---------------------------------------------------------------------------
CANONICAL_MATERIALS = {
    "cotton", "polyester", "leather", "faux leather", "suede", "wood",
    "hardwood", "engineered wood", "plywood", "particleboard", "bamboo",
    "metal", "steel", "alloy steel", "stainless steel", "aluminum", "iron",
    "cast iron", "brass", "copper", "zinc", "nickel", "titanium",
    "glass", "ceramic", "porcelain", "stoneware", "earthenware", "stone",
    "marble", "granite", "concrete", "clay",
    "plastic", "acrylic", "pvc", "polypropylene", "polyurethane", "resin",
    "silicone", "rubber", "latex", "vinyl", "foam", "fiberglass",
    "silk", "wool", "cashmere", "linen", "nylon", "rayon", "spandex",
    "elastane", "acetate", "microfiber", "canvas", "denim", "velvet", "felt",
    "jute", "hemp", "mesh", "fabric", "textile", "paper", "cardboard",
    "feathers", "down", "cork", "laminate", "veneer", "gel", "carbon fiber",
}

# Tokens that are not materials and must not become concepts.
MATERIAL_JUNK = {"no", "n/a", "na", "none", "other", "mixed", "assorted",
                 "imported", "upper", "sole", "lining", "insert", "cover",
                 "stuffing", "trim detail", "back cover", "front cover",
                 "solid fabric", "pattern fabric", "inner liner"}

SPLIT_RE = re.compile(r"[;,/]| and | with |\+")
PERCENT_RE = re.compile(r"\d+(?:\.\d+)?\s*%")
LABEL_RE = re.compile(r"^[A-Za-z][A-Za-z ]{0,24}:\s*")

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "scope": "translations merged; shades not merged",
    "colour": {},
    "material": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def canon(s):
    """Lowercase, strip, collapse whitespace, drop accents for lookup."""
    s = str(s).strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def deaccent(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s)
                   if not unicodedata.combining(c))


def normalise_colour(term):
    """Returns (canonical, status)."""
    t = canon(term)
    if not t:
        return None, "empty"
    if t in CANONICAL_COLOURS:
        return t, "already_canonical"
    if t in COLOUR_TRANSLATIONS:
        return COLOUR_TRANSLATIONS[t], "translated"
    d = deaccent(t)
    if d in COLOUR_TRANSLATIONS:
        return COLOUR_TRANSLATIONS[d], "translated_deaccented"
    if d in CANONICAL_COLOURS:
        return d, "already_canonical"
    return t, "unmapped"


def normalise_material(raw):
    """Split a composition string into canonical constituents.

    Returns (list_of_canonical, list_of_unmatched_tokens).
    """
    s = str(raw)
    s = PERCENT_RE.sub(" ", s)
    parts = [p for p in SPLIT_RE.split(s) if p and p.strip()]
    found, unmatched = [], []
    for p in parts:
        p = LABEL_RE.sub("", p)
        t = canon(p)
        if not t or t in MATERIAL_JUNK:
            continue
        if t in CANONICAL_MATERIALS:
            found.append(t)
            continue
        # longest canonical term contained in the token
        hits = sorted((m for m in CANONICAL_MATERIALS if m in t),
                      key=len, reverse=True)
        if hits:
            found.append(hits[0])
        else:
            unmatched.append(t)
    return sorted(set(found)), unmatched


# ---------------------------------------------------------------------------
# 1. Recompute the true baseline from source, with per-entry pairing
# ---------------------------------------------------------------------------
section("1. TRUE BASELINE FROM SOURCE")

for f in ("sample_400.json", "mpkg-kg.ttl"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")

with open("sample_400.json") as fh:
    sample = json.load(fh)

# Pair each colour entry with its OWN standardized values.
before_pairs = defaultdict(set)     # raw concept -> surfaces, correctly paired
colour_entries = 0
for rec in sample.values():
    for c in (rec.get("color") or []):
        if not isinstance(c, dict):
            continue
        surf = c.get("value")
        for sv in (c.get("standardized_values") or []):
            if surf:
                before_pairs[canon(sv)].add(canon(surf))
                colour_entries += 1

before_merge = (sum(len(v) for v in before_pairs.values()) / len(before_pairs)
                if before_pairs else 0)
print(f"  colour entries with standardized values: {colour_entries}")
print(f"  raw concepts (correctly paired)        : {len(before_pairs)}")
print(f"  TRUE mean surfaces per concept BEFORE  : {before_merge:.3f}")
print(f"  (audit_normalisation reported 2.205; that was a product-level")
print(f"   cross-product, not a per-entry pairing)")

REPORT["colour"]["before"] = {
    "concepts": len(before_pairs),
    "true_mean_surfaces_per_concept": round(before_merge, 3),
    "note": "audit_normalisation.py reported 2.205 via a product-level cross-product",
}


# ---------------------------------------------------------------------------
# 2. Apply colour normalisation
# ---------------------------------------------------------------------------
section("2. COLOUR NORMALISATION")

after_pairs = defaultdict(set)
status_counts = Counter()
unmapped_terms = Counter()
product_colour = defaultdict(set)   # item_id -> canonical concepts

for iid, rec in sample.items():
    for c in (rec.get("color") or []):
        if not isinstance(c, dict):
            continue
        surf = canon(c.get("value") or "")
        for sv in (c.get("standardized_values") or []):
            cn, status = normalise_colour(sv)
            status_counts[status] += 1
            if status == "unmapped":
                unmapped_terms[cn] += 1
            if cn:
                product_colour[iid].add(cn)
                if surf:
                    after_pairs[cn].add(surf)

after_merge = (sum(len(v) for v in after_pairs.values()) / len(after_pairs)
               if after_pairs else 0)

REPORT["colour"]["after"] = {
    "concepts": len(after_pairs),
    "mean_surfaces_per_concept": round(after_merge, 3),
    "status_counts": dict(status_counts),
    "unmapped_terms": dict(unmapped_terms.most_common(40)),
    "n_unmapped_distinct": len(unmapped_terms),
    "products_with_colour": len(product_colour),
}

print(f"  concepts after : {len(after_pairs)} (was {len(before_pairs)})")
print(f"  mean surfaces  : {after_merge:.3f} (was {before_merge:.3f})")
print(f"  status         : {dict(status_counts)}")
print(f"  unmapped terms : {len(unmapped_terms)} distinct")
for t, n in unmapped_terms.most_common(12):
    print(f"    {n:4d}  {t}")


# ---------------------------------------------------------------------------
# 3. Apply material normalisation
# ---------------------------------------------------------------------------
section("3. MATERIAL NORMALISATION")

product_material = defaultdict(set)
mat_unmatched = Counter()
mat_source_strings = 0
composite_split = 0

def en_values(field):
    out = []
    for it in (field or []):
        if isinstance(it, dict) and str(it.get("language_tag", "")).startswith("en_US"):
            if it.get("value"):
                out.append(it["value"])
    return out

for iid, rec in sample.items():
    for raw in en_values(rec.get("material"))[:1]:
        mat_source_strings += 1
        found, unmatched = normalise_material(raw)
        if len(found) > 1:
            composite_split += 1
        for f_ in found:
            product_material[iid].add(f_)
        for u in unmatched:
            mat_unmatched[u] += 1

mat_concepts = {m for s in product_material.values() for m in s}
REPORT["material"] = {
    "source_strings": mat_source_strings,
    "products_with_material": len(product_material),
    "canonical_concepts_used": len(mat_concepts),
    "strings_split_into_multiple": composite_split,
    "unmatched_tokens": dict(mat_unmatched.most_common(40)),
    "n_unmatched_distinct": len(mat_unmatched),
}
print(f"  source strings          : {mat_source_strings}")
print(f"  products with material  : {len(product_material)}")
print(f"  canonical concepts used : {len(mat_concepts)}")
print(f"  composition strings split into 2+: {composite_split}")
print(f"  unmatched tokens        : {len(mat_unmatched)} distinct")
for t, n in mat_unmatched.most_common(12):
    print(f"    {n:4d}  {t}")


# ---------------------------------------------------------------------------
# 4. Rewrite the graph
# ---------------------------------------------------------------------------
section("4. REWRITE GRAPH")

shutil.copy2("mpkg-kg.ttl", "mpkg-kg-prenorm.ttl")
print("  backup: mpkg-kg-prenorm.ttl")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")
before_triples = len(g)

# Remove old colour and material concepts and their links.
for cls, prop in ((MPKG.NormalizedColor, MPKG.hasNormalizedColor),
                  (MPKG.NormalizedMaterial, MPKG.hasNormalizedMaterial)):
    for c in list(g.subjects(RDF.type, cls)):
        for p, o in list(g.predicate_objects(c)):
            g.remove((c, p, o))
    for s, o in list(g.subject_objects(prop)):
        g.remove((s, prop, o))
# hasFabricType points at material concepts; clear and re-derive.
for s, o in list(g.subject_objects(MPKG.hasFabricType)):
    g.remove((s, MPKG.hasFabricType, o))

# Add normalised colour concepts.
for iid, concepts in product_colour.items():
    prod = D[f"product/{iid}"]
    for cn in concepts:
        c = D[f"color/{re.sub(r'[^a-z0-9]+', '-', cn).strip('-')}"]
        g.add((c, RDF.type, MPKG.NormalizedColor))
        g.add((c, SKOS.prefLabel, Literal(cn, lang="en")))
        g.add((prod, MPKG.hasNormalizedColor, c))

# Add normalised material concepts.
for iid, concepts in product_material.items():
    prod = D[f"product/{iid}"]
    for mn in concepts:
        m = D[f"material/{re.sub(r'[^a-z0-9]+', '-', mn).strip('-')}"]
        g.add((m, RDF.type, MPKG.NormalizedMaterial))
        g.add((m, SKOS.prefLabel, Literal(mn, lang="en")))
        g.add((prod, MPKG.hasNormalizedMaterial, m))

# Re-derive fabric type, normalised the same way, then re-apply the H4
# subproperty entailment.
fabric_products = set()
for iid, rec in sample.items():
    vals = en_values(rec.get("fabric_type"))
    if not vals:
        continue
    found, unmatched = normalise_material(vals[0])
    for u in unmatched:
        mat_unmatched[u] += 1
    for f_ in found:
        m = D[f"material/{re.sub(r'[^a-z0-9]+', '-', f_).strip('-')}"]
        g.add((m, RDF.type, MPKG.NormalizedMaterial))
        g.add((m, SKOS.prefLabel, Literal(f_, lang="en")))
        g.add((D[f"product/{iid}"], MPKG.hasFabricType, m))
        fabric_products.add(iid)

recovered = 0
for s, o in list(g.subject_objects(MPKG.hasFabricType)):
    if (s, MPKG.hasNormalizedMaterial, o) not in g:
        g.add((s, MPKG.hasNormalizedMaterial, o))
        recovered += 1

# H4 recovery population: fabric type present, no asserted material.
products = set(g.subjects(RDF.type, MPKG.Product))
has_fabric = {s for s in g.subjects(MPKG.hasFabricType, None) if s in products}
has_mat_asserted = {s for s in g.subjects(SDO.material, None) if s in products}
recovery_pop = len(has_fabric - has_mat_asserted)

REPORT["graph"] = {
    "triples_before": before_triples,
    "triples_after": len(g),
    "fabric_products": len(fabric_products),
    "material_links_added_by_entailment": recovered,
    "h4_recovery_population": recovery_pop,
}
print(f"  triples: {before_triples} -> {len(g)}")
print(f"  fabric-type products: {len(fabric_products)}")
print(f"  H4 recovery population after normalisation: {recovery_pop} "
      f"(was 15 before)")

g.serialize("mpkg-kg.ttl", format="turtle")
print("  written: mpkg-kg.ttl")


# ---------------------------------------------------------------------------
# 5. Appendix tables
# ---------------------------------------------------------------------------
section("5. APPENDIX TABLES")

lines = ["# Colour translation table", "",
         "Merges translations, not shades. `Noir` becomes `black`; `navy` and",
         "`denim` remain distinct from `blue`.", "",
         "| Source term | Canonical |", "|---|---|"]
for k in sorted(COLOUR_TRANSLATIONS):
    lines.append(f"| {k} | {COLOUR_TRANSLATIONS[k]} |")
lines += ["", f"Canonical colours ({len(CANONICAL_COLOURS)}): "
              + ", ".join(sorted(CANONICAL_COLOURS)), "",
          f"Unmapped terms encountered: {len(unmapped_terms)}"]
if unmapped_terms:
    lines += ["", "| Unmapped term | Occurrences |", "|---|---|"]
    lines += [f"| {t} | {n} |" for t, n in unmapped_terms.most_common()]
open("colour_mapping.md", "w").write("\n".join(lines) + "\n")

lines = ["# Controlled material vocabulary", "",
         f"{len(CANONICAL_MATERIALS)} canonical materials. Composition strings",
         "are split on separators, percentages and component labels removed,",
         "and each constituent matched against this list.", "",
         "| Canonical material |", "|---|"]
lines += [f"| {m} |" for m in sorted(CANONICAL_MATERIALS)]
lines += ["", f"Excluded as non-material tokens: {', '.join(sorted(MATERIAL_JUNK))}",
          "", f"Unmatched tokens encountered: {len(mat_unmatched)}"]
if mat_unmatched:
    lines += ["", "| Unmatched token | Occurrences |", "|---|---|"]
    lines += [f"| {t} | {n} |" for t, n in mat_unmatched.most_common()]
open("material_vocabulary.md", "w").write("\n".join(lines) + "\n")

REPORT["material"]["unmatched_tokens"] = dict(mat_unmatched.most_common(40))
REPORT["material"]["n_unmatched_distinct"] = len(mat_unmatched)

with open("normalisation_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, ensure_ascii=False, default=str)

print("  written: colour_mapping.md, material_vocabulary.md,")
print("           normalisation_report.json")
print("\n  Next: rerun audit_normalisation.py to confirm the merge factor")
print("  improved, then build_04_competency_queries.py for CQ5, CQ6, CQ7.")
