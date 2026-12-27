"""
Phase 4e, corrected: normalisation with unicode-safe IRIs and full coverage.

Two defects in build_08_normalise.py, both found by inspecting CQ5 and CQ6
output rather than by the script reporting them:

  1. IRI COLLISION. The concept slug was re.sub(r'[^a-z0-9]+', '-', term),
     which strips every non-ASCII character. For Hebrew, Chinese, Arabic and
     Korean terms this produced an EMPTY slug, so all 175 unmapped values
     collapsed into one concept at .../data/color/ carrying every label at
     once. CQ5 and CQ6 results from that run are meaningless.

  2. INCOMPLETE TABLE. The translation table covered European languages only.
     48.5% of colour values (175 of 361) went unmapped, nearly all CJK,
     Arabic, Hebrew and Korean. The earlier audit had already shown "cerna"
     and "Siyah"; that signal was not followed through.

Fixes: a unicode-safe slug that falls back to a hash so distinct terms always
get distinct IRIs, and translation tables extended to cover every term the
previous run reported as unmapped.

TRANSLATIONS ARE AUTHOR-SUPPLIED. They are listed exhaustively in
colour_mapping.md for the manuscript appendix and should be spot-checked by a
reader of each language before submission. Terms this table cannot resolve are
reported, kept as distinct concepts, and never merged into a bucket.

Scope is unchanged: translations are merged, shades are not. "light brown"
stays distinct from "brown", as "navy" stays distinct from "blue".

Safe to run on either the pre- or post-normalisation graph: colour and
material concepts are rebuilt from sample_400.json each time. The
pre-normalisation backup is never overwritten once it exists.

Inputs : sample_400.json, mpkg-kg.ttl
Outputs: mpkg-kg.ttl, mpkg-kg-prenorm.ttl (created once),
         normalisation_report.json, colour_mapping.md, material_vocabulary.md
"""

import hashlib
import json
import os
import re
import shutil
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone

from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
D = Namespace("https://w3id.org/mpkg/data/")

# ---------------------------------------------------------------------------
# Colour translations. Author-supplied; verify before submission.
# ---------------------------------------------------------------------------
COLOUR_TRANSLATIONS = {
    # --- European (from the first pass) ---
    "negro": "black", "nero": "black", "noir": "black", "schwarz": "black",
    "preto": "black", "zwart": "black", "cerna": "black", "černá": "black",
    "siyah": "black", "musta": "black", "svart": "black", "czarny": "black",
    "blanco": "white", "branco": "white", "bianco": "white", "blanc": "white",
    "weiss": "white", "weiß": "white", "wit": "white", "beyaz": "white",
    "bialy": "white", "biały": "white", "vit": "white",
    "gris": "gray", "grau": "gray", "grigio": "gray", "cinza": "gray",
    "grijs": "gray", "grey": "gray", "gri": "gray", "szary": "gray",
    "braun": "brown", "marron": "brown", "marrón": "brown", "marrom": "brown",
    "bruin": "brown", "marrone": "brown", "kahverengi": "brown",
    "brązowy": "brown", "brun": "brown",
    "azul": "blue", "blau": "blue", "bleu": "blue", "blauw": "blue",
    "blu": "blue", "mavi": "blue", "niebieski": "blue",
    "rojo": "red", "rosso": "red", "rouge": "red", "rot": "red",
    "vermelho": "red", "rood": "red", "kirmizi": "red", "kırmızı": "red",
    "czerwony": "red",
    "verde": "green", "grun": "green", "grün": "green", "vert": "green",
    "groen": "green", "yesil": "green", "yeşil": "green", "zielony": "green",
    "amarillo": "yellow", "amarelo": "yellow", "gelb": "yellow",
    "jaune": "yellow", "giallo": "yellow", "geel": "yellow",
    "sari": "yellow", "sarı": "yellow",
    "naranja": "orange", "laranja": "orange", "arancione": "orange",
    "oranje": "orange", "turuncu": "orange",
    "rosa": "pink", "rose": "pink", "roze": "pink", "pembe": "pink",
    "morado": "purple", "roxo": "purple", "roxa": "purple",
    "violett": "purple", "viola": "purple", "mor": "purple",
    "paars": "purple",
    "bege": "beige", "beis": "beige",
    "dourado": "gold", "dorado": "gold", "oro": "gold",
    "altin": "gold", "altın": "gold",
    "prata": "silver", "plata": "silver", "silber": "silver",
    "argent": "silver", "argento": "silver", "zilver": "silver",
    "marfil": "ivory", "marfíl": "ivory", "marfim": "ivory",
    "avorio": "ivory", "elfenbein": "ivory",

    # --- Chinese (simplified and traditional) ---
    "黑色": "black", "白色": "white", "灰色": "gray", "棕色": "brown",
    "咖啡色": "brown", "蓝色": "blue", "藍色": "blue", "红色": "red",
    "紅色": "red", "绿色": "green", "綠色": "green", "黄色": "yellow",
    "黃色": "yellow", "紫色": "purple", "粉色": "pink", "橙色": "orange",
    "米色": "beige", "金色": "gold", "银色": "silver", "銀色": "silver",
    "象牙色": "ivory",

    # --- Japanese ---
    "ブラック": "black", "ホワイト": "white", "グレー": "gray",
    "ブラウン": "brown", "ブルー": "blue", "レッド": "red",
    "グリーン": "green", "ベージュ": "beige", "アイボリー": "ivory",

    # --- Korean ---
    "블랙": "black", "하얀색": "white", "화이트": "white", "그레이": "gray",
    "브라운": "brown", "블루": "blue", "레드": "red", "그린": "green",
    "베이지": "beige", "퍼플": "purple", "핑크": "pink",
    "아이보리": "ivory", "실버": "silver", "골드": "gold",

    # --- Arabic ---
    "اسود": "black", "أسود": "black", "ابيض": "white", "أبيض": "white",
    "رمادي": "gray", "بني": "brown", "ازرق": "blue", "أزرق": "blue",
    "بلو ازور": "blue", "احمر": "red", "أحمر": "red", "اخضر": "green",
    "أخضر": "green", "بنفسجي": "purple", "عاجي": "ivory",
    "ذهبي": "gold", "فضي": "silver", "بيج": "beige",

    # --- Hebrew ---
    "שחור": "black", "לבן": "white", "אפור": "gray", "חום": "brown",
    "חום בהיר": "light brown", "כחול": "blue", "אדום": "red",
    "ירוק": "green", "סגול": "purple", "צהוב": "yellow",
    "ורוד": "pink", "כסוף": "silver", "זהב": "gold", "שנהב": "ivory",
    "בז'": "beige",
}

CANONICAL_COLOURS = {
    "black", "white", "gray", "brown", "light brown", "blue", "red", "green",
    "yellow", "orange", "pink", "purple", "beige", "gold", "silver", "bronze",
    "tan", "ivory", "cream", "navy", "teal", "turquoise", "maroon",
    "burgundy", "olive", "khaki", "charcoal", "multi", "clear", "natural",
    "copper", "rose gold", "off-white", "chrome", "espresso", "walnut", "oak",
}

# ---------------------------------------------------------------------------
# Materials. Extended with every real material the first pass left unmatched.
# ---------------------------------------------------------------------------
CANONICAL_MATERIALS = {
    "cotton", "polyester", "leather", "faux leather", "suede", "wood",
    "hardwood", "engineered wood", "plywood", "particleboard", "bamboo",
    "teak", "pine", "oak", "walnut", "rattan", "wicker", "cork",
    "metal", "steel", "alloy steel", "stainless steel", "aluminum", "iron",
    "cast iron", "brass", "copper", "zinc", "nickel", "titanium", "gold",
    "silver", "chrome",
    "glass", "ceramic", "porcelain", "stoneware", "earthenware", "stone",
    "marble", "granite", "concrete", "clay",
    "plastic", "acrylic", "pvc", "polypropylene", "polyurethane", "resin",
    "silicone", "rubber", "latex", "vinyl", "foam", "fiberglass", "nitrile",
    "pla", "abs",
    "silk", "wool", "cashmere", "linen", "nylon", "rayon", "spandex",
    "elastane", "acetate", "microfiber", "canvas", "denim", "velvet", "felt",
    "jute", "hemp", "sisal", "mesh", "fabric", "textile", "plush",
    "synthetic", "paper", "cardboard", "feathers", "down", "laminate",
    "veneer", "gel", "carbon fiber",
}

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
    "fixes": [
        "unicode-safe concept IRIs; the previous run collapsed all non-Latin "
        "colour terms into one concept with an empty slug",
        "translation table extended to CJK, Korean, Arabic and Hebrew",
        "material vocabulary extended with teak, rattan, wicker, pine, sisal, "
        "nitrile, pla, plush, synthetic, gold",
    ],
    "colour": {},
    "material": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def canon(s):
    return re.sub(r"\s+", " ", str(s).strip().lower())


def deaccent(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s)
                   if not unicodedata.combining(c))


def concept_slug(term):
    """Unicode-safe. Distinct terms ALWAYS get distinct IRIs."""
    base = re.sub(r"[^a-z0-9]+", "-", deaccent(str(term).lower())).strip("-")
    if not base:
        base = "x-" + hashlib.sha1(str(term).encode("utf-8")).hexdigest()[:12]
    return base


def normalise_colour(term):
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
    s = PERCENT_RE.sub(" ", str(raw))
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
        hits = sorted((m for m in CANONICAL_MATERIALS if m in t),
                      key=len, reverse=True)
        if hits:
            found.append(hits[0])
        else:
            unmatched.append(t)
    return sorted(set(found)), unmatched


def en_values(field):
    return [it["value"] for it in (field or [])
            if isinstance(it, dict)
            and str(it.get("language_tag", "")).startswith("en_US")
            and it.get("value")]


# ---------------------------------------------------------------------------
section("1. BASELINE FROM SOURCE")

for f in ("sample_400.json", "mpkg-kg.ttl"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")

with open("sample_400.json") as fh:
    sample = json.load(fh)

before_pairs = defaultdict(set)
for rec in sample.values():
    for c in (rec.get("color") or []):
        if isinstance(c, dict) and c.get("value"):
            for sv in (c.get("standardized_values") or []):
                before_pairs[canon(sv)].add(canon(c["value"]))

before_merge = (sum(len(v) for v in before_pairs.values()) / len(before_pairs)
                if before_pairs else 0)
REPORT["colour"]["before"] = {
    "concepts": len(before_pairs),
    "true_mean_surfaces_per_concept": round(before_merge, 3),
}
print(f"  raw concepts: {len(before_pairs)}, "
      f"mean surfaces {before_merge:.3f}")


# ---------------------------------------------------------------------------
section("2. COLOUR")

after_pairs = defaultdict(set)
status = Counter()
unmapped = Counter()
product_colour = defaultdict(set)

for iid, rec in sample.items():
    for c in (rec.get("color") or []):
        if not isinstance(c, dict):
            continue
        surf = canon(c.get("value") or "")
        for sv in (c.get("standardized_values") or []):
            cn, st = normalise_colour(sv)
            status[st] += 1
            if st == "unmapped":
                unmapped[cn] += 1
            if cn:
                product_colour[iid].add(cn)
                if surf:
                    after_pairs[cn].add(surf)

after_merge = (sum(len(v) for v in after_pairs.values()) / len(after_pairs)
               if after_pairs else 0)
total = sum(status.values())
REPORT["colour"]["after"] = {
    "concepts": len(after_pairs),
    "mean_surfaces_per_concept": round(after_merge, 3),
    "status_counts": dict(status),
    "unmapped_rate": round(status["unmapped"] / total, 4) if total else 0,
    "unmapped_terms": dict(unmapped.most_common(60)),
    "n_unmapped_distinct": len(unmapped),
    "products_with_colour": len(product_colour),
}
print(f"  concepts: {len(before_pairs)} -> {len(after_pairs)}")
print(f"  mean surfaces per concept: {before_merge:.3f} -> {after_merge:.3f}")
print(f"  status: {dict(status)}")
print(f"  unmapped: {status['unmapped']} of {total} "
      f"({status['unmapped']/total:.1%} was 48.5%), "
      f"{len(unmapped)} distinct")
for t, n in unmapped.most_common(10):
    print(f"    {n:4d}  {t}")

# Verify the IRI collision is gone.
slugs = {concept_slug(c) for c in after_pairs}
collision = len(after_pairs) - len(slugs)
REPORT["colour"]["iri_collisions"] = collision
print(f"\n  distinct concepts {len(after_pairs)} -> distinct IRIs {len(slugs)}"
      f"  collisions: {collision}")
if collision:
    sys.exit("IRI COLLISION STILL PRESENT. Do not proceed.")


# ---------------------------------------------------------------------------
section("3. MATERIAL")

product_material = defaultdict(set)
mat_unmatched = Counter()
n_src = split_multi = 0
for iid, rec in sample.items():
    for raw in en_values(rec.get("material"))[:1]:
        n_src += 1
        found, un = normalise_material(raw)
        if len(found) > 1:
            split_multi += 1
        product_material[iid].update(found)
        for u in un:
            mat_unmatched[u] += 1

mat_concepts = {m for s in product_material.values() for m in s}
REPORT["material"] = {
    "source_strings": n_src,
    "products_with_material": len(product_material),
    "canonical_concepts_used": len(mat_concepts),
    "strings_split_into_multiple": split_multi,
    "n_unmatched_distinct": len(mat_unmatched),
}
print(f"  products with material: {len(product_material)}")
print(f"  canonical concepts used: {len(mat_concepts)}")
print(f"  unmatched tokens: {len(mat_unmatched)} distinct (was 12)")
for t, n in mat_unmatched.most_common(10):
    print(f"    {n:4d}  {t}")


# ---------------------------------------------------------------------------
section("4. REWRITE GRAPH")

if not os.path.exists("mpkg-kg-prenorm.ttl"):
    shutil.copy2("mpkg-kg.ttl", "mpkg-kg-prenorm.ttl")
    print("  backup created: mpkg-kg-prenorm.ttl")
else:
    print("  mpkg-kg-prenorm.ttl exists; NOT overwritten")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")
before_triples = len(g)

for cls, prop in ((MPKG.NormalizedColor, MPKG.hasNormalizedColor),
                  (MPKG.NormalizedMaterial, MPKG.hasNormalizedMaterial)):
    for c in list(g.subjects(RDF.type, cls)):
        for p, o in list(g.predicate_objects(c)):
            g.remove((c, p, o))
    for s, o in list(g.subject_objects(prop)):
        g.remove((s, prop, o))
for s, o in list(g.subject_objects(MPKG.hasFabricType)):
    g.remove((s, MPKG.hasFabricType, o))

for iid, concepts in product_colour.items():
    prod = D[f"product/{iid}"]
    for cn in concepts:
        c = D[f"color/{concept_slug(cn)}"]
        g.add((c, RDF.type, MPKG.NormalizedColor))
        g.add((c, SKOS.prefLabel, Literal(cn, lang="en")))
        g.add((prod, MPKG.hasNormalizedColor, c))

for iid, concepts in product_material.items():
    prod = D[f"product/{iid}"]
    for mn in concepts:
        m = D[f"material/{concept_slug(mn)}"]
        g.add((m, RDF.type, MPKG.NormalizedMaterial))
        g.add((m, SKOS.prefLabel, Literal(mn, lang="en")))
        g.add((prod, MPKG.hasNormalizedMaterial, m))

fabric_products = set()
for iid, rec in sample.items():
    vals = en_values(rec.get("fabric_type"))
    if not vals:
        continue
    found, un = normalise_material(vals[0])
    for u in un:
        mat_unmatched[u] += 1
    for f_ in found:
        m = D[f"material/{concept_slug(f_)}"]
        g.add((m, RDF.type, MPKG.NormalizedMaterial))
        g.add((m, SKOS.prefLabel, Literal(f_, lang="en")))
        g.add((D[f"product/{iid}"], MPKG.hasFabricType, m))
        fabric_products.add(iid)

recovered = 0
for s, o in list(g.subject_objects(MPKG.hasFabricType)):
    if (s, MPKG.hasNormalizedMaterial, o) not in g:
        g.add((s, MPKG.hasNormalizedMaterial, o))
        recovered += 1

products = set(g.subjects(RDF.type, MPKG.Product))
has_fabric = {s for s in g.subjects(MPKG.hasFabricType, None) if s in products}
has_mat = {s for s in g.subjects(SDO.material, None) if s in products}
recovery_pop = len(has_fabric - has_mat)

REPORT["graph"] = {
    "triples_before": before_triples,
    "triples_after": len(g),
    "fabric_products": len(fabric_products),
    "material_links_added_by_entailment": recovered,
    "h4_recovery_population": recovery_pop,
}
print(f"  triples: {before_triples} -> {len(g)}")
print(f"  H4 recovery population: {recovery_pop}")
if recovery_pop >= 30:
    print("  >= 30: amendment 003 made H4 exploratory on the basis of 15.")
    print("  That amendment must be revisited BEFORE any generation run.")

g.serialize("mpkg-kg.ttl", format="turtle")
REPORT["material"]["unmatched_tokens"] = dict(mat_unmatched.most_common(40))
REPORT["material"]["n_unmatched_distinct"] = len(mat_unmatched)


# ---------------------------------------------------------------------------
section("5. APPENDIX TABLES")

lines = ["# Colour translation table", "",
         "Author-supplied. Merges translations, not shades: `Noir` becomes",
         "`black`; `navy` and `light brown` remain distinct.", "",
         "**These translations should be spot-checked by a reader of each",
         "language before submission.**", "",
         "| Source term | Canonical |", "|---|---|"]
lines += [f"| {k} | {COLOUR_TRANSLATIONS[k]} |" for k in sorted(COLOUR_TRANSLATIONS)]
lines += ["", f"Canonical colours ({len(CANONICAL_COLOURS)}): "
          + ", ".join(sorted(CANONICAL_COLOURS)), "",
          f"Unmapped terms: {len(unmapped)} distinct, "
          f"{status['unmapped']} occurrences "
          f"({status['unmapped']/total:.1%} of values)"]
if unmapped:
    lines += ["", "| Unmapped term | Occurrences |", "|---|---|"]
    lines += [f"| {t} | {n} |" for t, n in unmapped.most_common()]
open("colour_mapping.md", "w").write("\n".join(lines) + "\n")

lines = ["# Controlled material vocabulary", "",
         f"{len(CANONICAL_MATERIALS)} canonical materials. Composition strings",
         "are split on separators, percentages and component labels removed,",
         "each constituent matched against this list.", "",
         "| Canonical material |", "|---|"]
lines += [f"| {m} |" for m in sorted(CANONICAL_MATERIALS)]
lines += ["", f"Excluded as non-material: {', '.join(sorted(MATERIAL_JUNK))}",
          "", f"Unmatched tokens: {len(mat_unmatched)} distinct"]
if mat_unmatched:
    lines += ["", "| Unmatched token | Occurrences |", "|---|---|"]
    lines += [f"| {t} | {n} |" for t, n in mat_unmatched.most_common()]
open("material_vocabulary.md", "w").write("\n".join(lines) + "\n")

with open("normalisation_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, ensure_ascii=False, default=str)
print("  written: colour_mapping.md, material_vocabulary.md,")
print("           normalisation_report.json, mpkg-kg.ttl")
print("\n  Next: audit_normalisation.py, then build_04_competency_queries.py")
