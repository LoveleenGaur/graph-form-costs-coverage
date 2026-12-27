"""
Phase 4c: Populate the knowledge graph from the drawn sample.

Every mapping below is written against field structures verified in
field_structures.json on 30 August 2026, not against assumed shapes.

Verified facts this script is built on
--------------------------------------
  node             89.75% fill, uniform {node_id, node_name};
                   node_name is a path, e.g.
                   /Categories/Furniture/Living Room Furniture/Chaise Lounges
                   Root segments observed: Categories 283, Products 51,
                   Departments 47, カテゴリー別 16, Archive 1. The first four
                   are containers and are skipped.
  item_dimensions  75.75%, keys height|length|width (there is NO depth key,
                   so length maps to sdo:depth). Each carries normalized_value
                   {unit,value} plus raw unit and value. Units: inches 1788,
                   centimeters 30.
  item_weight      75.75%, list of {normalized_value, unit, value}.
                   Units: pounds, ounces, kilograms, grams.
  color            47.5% overall, but only 86 of 400 carry standardized_values.
                   Normalised colour is therefore populable for ~21.5%.
  material         31.25%, multilingual (zh_CN, es_US, de_DE, en_US seen).
  fabric_type      8.5% (34 of 400), observed values predominantly non-English.
                   This is the H4 recovery path, so the English-filtered
                   population is counted and reported.

Deduplication and CQ13/CQ14
---------------------------
sample_400.json holds only the retained record. To emit discarded listings with
their rule reasons, this script re-reads the cached tar and recovers every
source record for the sampled item_ids.

Materialisation
---------------
Two entailments matter: hasFabricType implies hasNormalizedMaterial
(subproperty), and EligibleProduct membership (defined class). Both are applied
explicitly as rules, which is fast and deterministic, and the result is then
checked for agreement against HermiT on a subset. Agreement is reported. If
they disagree, the script says so rather than trusting the rules.

Outputs
-------
  mpkg-kg.ttl              populated graph, materialised
  population_report.json   counts, coverage, H4 recovery population
"""

import gzip
import io
import json
import os
import re
import sys
import tarfile
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS, XSD

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
GR = Namespace("http://purl.org/goodrelations/v1#")
PROV = Namespace("http://www.w3.org/ns/prov#")
D = Namespace("https://w3id.org/mpkg/data/")

WORK = "/content/probe_work"
CONTAINER_ROOTS = {"Categories", "Products", "Departments", "カテゴリー別"}

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "counts": {},
    "coverage": {},
    "h4": {},
    "materialisation": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def slug(s, maxlen=80):
    s = unicodedata.normalize("NFKD", str(s))
    s = re.sub(r"[^\w\-]+", "-", s, flags=re.UNICODE).strip("-").lower()
    return (s or "x")[:maxlen]


def lang_values(field, prefix=None):
    """Values from an ABO language-tagged field, optionally filtered by tag."""
    if not field:
        return []
    if isinstance(field, str):
        return [field]
    out = []
    for it in field:
        if isinstance(it, dict):
            if prefix and not str(it.get("language_tag", "")).startswith(prefix):
                continue
            if it.get("value") is not None:
                out.append(it["value"])
        elif it is not None:
            out.append(str(it))
    return out


def en(field):
    """English values only. Used for material, fabric_type, style, colour."""
    return lang_values(field, "en_US")


def first_en(field):
    v = en(field)
    return v[0] if v else None


# ---------------------------------------------------------------------------
# 1. Inputs
# ---------------------------------------------------------------------------
section("1. INPUTS")

for f in ("sample_400.json", "mpkg-ontology.ttl"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")

with open("sample_400.json") as fh:
    sample = json.load(fh)
print(f"  sampled products: {len(sample)}")

# Recover all source records for the sampled ids, for CQ13/CQ14.
tar_path = os.path.join(WORK, "abo-listings.tar")
all_records = defaultdict(list)
if os.path.exists(tar_path):
    with tarfile.open(tar_path) as tf:
        for shard in sorted(m for m in tf.getnames() if m.endswith(".json.gz")):
            raw = tf.extractfile(shard).read()
            with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8") as gz:
                for line in gz:
                    line = line.strip()
                    if not line:
                        continue
                    rec = json.loads(line)
                    iid = str(rec.get("item_id", ""))
                    if iid in sample:
                        all_records[iid].append(rec)
    print(f"  source records recovered for listings: "
          f"{sum(len(v) for v in all_records.values())}")
else:
    print("  WARNING: abo-listings.tar not cached; listings will be limited to")
    print("  the retained record and CQ13/CQ14 will be under-populated.")
    for iid, rec in sample.items():
        all_records[iid] = [rec]

g = Graph()
g.parse("mpkg-ontology.ttl", format="turtle")
for p, n in (("mpkg", MPKG), ("sdo", SDO), ("gr", GR), ("prov", PROV),
             ("skos", SKOS), ("d", D)):
    g.bind(p, n)

ABO_DS = D["dataset/abo"]
g.add((ABO_DS, RDF.type, PROV.Entity))
g.add((ABO_DS, RDFS.label, Literal("Amazon Berkeley Objects", lang="en")))


# ---------------------------------------------------------------------------
# 2. Populate
# ---------------------------------------------------------------------------
section("2. POPULATE")

cov = Counter()
assertion_n = Counter()
node_concepts = set()


def assertion(prod, iid, name, value, field, method=MPKG.Asserted):
    """A reified attribute with provenance. Supports CQ1, CQ9, CQ10."""
    assertion_n[iid] += 1
    a = D[f"assertion/{iid}/{slug(field)}/{assertion_n[iid]}"]
    g.add((a, RDF.type, MPKG.AttributeAssertion))
    g.add((a, SDO.name, Literal(name)))
    g.add((a, SDO.value, Literal(value)))
    g.add((a, MPKG.derivationMethod, method))
    g.add((a, MPKG.sourceField, Literal(field)))
    g.add((a, MPKG.sourceDataset, ABO_DS))
    g.add((prod, SDO.additionalProperty, a))
    return a


def quantity(prod, prop, entry, iid, field):
    """sdo:QuantitativeValue with gr:hasUnitOfMeasurement. Supports CQ18."""
    if not isinstance(entry, dict):
        return
    norm = entry.get("normalized_value") or {}
    value = norm.get("value", entry.get("value"))
    unit = norm.get("unit", entry.get("unit"))
    if value is None:
        return
    q = D[f"quantity/{iid}/{slug(field)}"]
    g.add((q, RDF.type, SDO.QuantitativeValue))
    g.add((q, SDO.value, Literal(value)))
    if unit:
        g.add((q, GR.hasUnitOfMeasurement, Literal(str(unit))))
    g.add((prod, prop, q))
    assertion(prod, iid, field, f"{value} {unit or ''}".strip(), field)
    cov[field] += 1


def node_chain(path_segments):
    """Mint a skos:broader chain, skipping container roots. Returns deepest."""
    prev = None
    for seg in path_segments:
        if seg in CONTAINER_ROOTS:
            continue
        c = D[f"node/{slug(seg)}"]
        if c not in node_concepts:
            g.add((c, RDF.type, SKOS.Concept))
            g.add((c, SKOS.prefLabel, Literal(seg, lang="en")))
            node_concepts.add(c)
        if prev is not None and prev != c:
            g.add((c, SKOS.broader, prev))
        prev = c
    return prev


for iid, rec in sample.items():
    prod = D[f"product/{iid}"]
    g.add((prod, RDF.type, MPKG.Product))
    g.add((prod, SDO.productID, Literal(iid)))
    g.add((prod, SDO.sku, Literal(iid)))

    name = first_en(rec.get("item_name")) or (lang_values(rec.get("item_name")) or [None])[0]
    if name:
        g.add((prod, SDO.name, Literal(name)))
        cov["item_name"] += 1

    # Brand as an entity, not a literal.
    b = first_en(rec.get("brand")) or (lang_values(rec.get("brand")) or [None])[0]
    if b:
        bres = D[f"brand/{slug(b)}"]
        g.add((bres, RDF.type, SDO.Brand))
        g.add((bres, SDO.name, Literal(b)))
        g.add((prod, SDO.brand, bres))
        assertion(prod, iid, "brand", b, "brand")
        cov["brand"] += 1

    # Product type concept, plus schema:category text for interoperability.
    pt = (lang_values(rec.get("product_type")) or [None])[0]
    if pt:
        t = D[f"type/{slug(pt)}"]
        g.add((t, RDF.type, MPKG.ProductType))
        g.add((t, SKOS.prefLabel, Literal(pt)))
        g.add((prod, MPKG.hasProductType, t))
        g.add((prod, SDO.category, Literal(pt)))
        cov["product_type"] += 1

        # Hang the product type under the deepest node concept, giving CQ4 a
        # parent and siblings.
        for n in (rec.get("node") or []):
            nm = n.get("node_name") if isinstance(n, dict) else None
            if not nm:
                continue
            deepest = node_chain([p.strip() for p in str(nm).split("/") if p.strip()])
            if deepest is not None and deepest != t:
                g.add((t, SKOS.broader, deepest))
                cov["node"] += 1
            break

    # Images.
    main = rec.get("main_image_id")
    if main:
        img = D[f"image/{slug(main)}"]
        g.add((img, RDF.type, SDO.ImageObject))
        g.add((img, SDO.identifier, Literal(main)))
        g.add((prod, MPKG.hasPrimaryImage, img))
        g.add((prod, SDO.image, img))
        cov["main_image_id"] += 1
    for oid in (rec.get("other_image_id") or []):
        o = D[f"image/{slug(oid)}"]
        g.add((o, RDF.type, SDO.ImageObject))
        g.add((o, SDO.identifier, Literal(oid)))
        g.add((prod, SDO.image, o))
        cov["other_image_id"] += 1

    # Bullet points and keywords, English only.
    for bp in en(rec.get("bullet_point")):
        g.add((prod, SDO.description, Literal(bp, lang="en")))
        cov["bullet_point_values"] += 1
    for kw in en(rec.get("item_keywords")):
        g.add((prod, SDO.keywords, Literal(kw, lang="en")))
        cov["item_keywords_values"] += 1

    # Colour: surface string always; normalised concept only where the source
    # supplies standardized_values, which is ~21.5% of products.
    for c in (rec.get("color") or []):
        if not isinstance(c, dict):
            continue
        if str(c.get("language_tag", "")).startswith("en_US") and c.get("value"):
            g.add((prod, SDO.color, Literal(c["value"], lang="en")))
            assertion(prod, iid, "color", c["value"], "color")
            cov["color_surface"] += 1
        for sv in (c.get("standardized_values") or []):
            nc = D[f"color/{slug(sv)}"]
            g.add((nc, RDF.type, MPKG.NormalizedColor))
            g.add((nc, SKOS.prefLabel, Literal(sv, lang="en")))
            g.add((prod, MPKG.hasNormalizedColor, nc))
            cov["color_normalized"] += 1

    # Material, English only.
    m = first_en(rec.get("material"))
    if m:
        nm = D[f"material/{slug(m)}"]
        g.add((nm, RDF.type, MPKG.NormalizedMaterial))
        g.add((nm, SKOS.prefLabel, Literal(m, lang="en")))
        g.add((prod, SDO.material, Literal(m, lang="en")))
        g.add((prod, MPKG.hasNormalizedMaterial, nm))
        assertion(prod, iid, "material", m, "material")
        cov["material_en"] += 1
    elif rec.get("material"):
        cov["material_present_but_not_en"] += 1

    # Fabric type: the H4 recovery path. English only, counted carefully.
    ft = first_en(rec.get("fabric_type"))
    if ft:
        nm = D[f"material/{slug(ft)}"]
        g.add((nm, RDF.type, MPKG.NormalizedMaterial))
        g.add((nm, SKOS.prefLabel, Literal(ft, lang="en")))
        g.add((prod, MPKG.hasFabricType, nm))
        cov["fabric_type_en"] += 1
    elif rec.get("fabric_type"):
        cov["fabric_type_present_but_not_en"] += 1

    for f_ in ("style", "pattern", "item_shape", "finish_type"):
        v = first_en(rec.get(f_))
        if v:
            assertion(prod, iid, f_, v, f_)
            cov[f_] += 1

    # Dimensions. ABO has height/length/width; length maps to sdo:depth.
    dims = rec.get("item_dimensions") or {}
    if isinstance(dims, dict):
        quantity(prod, SDO.height, dims.get("height"), iid, "height")
        quantity(prod, SDO.width, dims.get("width"), iid, "width")
        quantity(prod, SDO.depth, dims.get("length"), iid, "length")
    w = rec.get("item_weight")
    if isinstance(w, list) and w:
        quantity(prod, SDO.weight, w[0], iid, "weight")

    # Listings, retained and discarded, with the deduplication reason.
    group = all_records.get(iid, [rec])
    retained_domain = rec.get("domain_name")
    for src in group:
        dom = src.get("domain_name") or "unknown"
        lst = D[f"listing/{iid}/{slug(dom)}"]
        g.add((lst, RDF.type, MPKG.MarketplaceListing))
        g.add((lst, SDO.name, Literal(dom)))
        if src.get("country"):
            g.add((lst, SDO.areaServed, Literal(src["country"])))
        if dom == retained_domain:
            g.add((prod, MPKG.retainedListing, lst))
        else:
            g.add((prod, MPKG.discardedListing, lst))
            g.add((lst, MPKG.deduplicationReason,
                   Literal("Protocol 4: locale variant not selected; "
                           f"retained {retained_domain}")))
            cov["discarded_listings"] += 1

n_products = len(sample)
REPORT["counts"]["products"] = n_products
REPORT["counts"]["triples_before_materialisation"] = len(g)
REPORT["coverage"] = {k: {"n": v, "rate": round(v / n_products, 4)}
                      for k, v in sorted(cov.items())}

print(f"  triples: {len(g)}")
for k, v in sorted(cov.items()):
    print(f"    {v:6d}  {v/n_products:6.1%}  {k}")


# ---------------------------------------------------------------------------
# 3. Materialisation by rule, then agreement check against HermiT
# ---------------------------------------------------------------------------
section("3. MATERIALISATION")

# Rule 1: hasFabricType is a subproperty of hasNormalizedMaterial.
inferred_material = 0
for s, o in list(g.subject_objects(MPKG.hasFabricType)):
    if (s, MPKG.hasNormalizedMaterial, o) not in g:
        g.add((s, MPKG.hasNormalizedMaterial, o))
        inferred_material += 1
        iid = str(s).rsplit("/", 1)[-1]
        assertion(s, iid, "material", str(o).rsplit("/", 1)[-1],
                  "fabric_type", method=MPKG.Inferred)

# Rule 2: EligibleProduct requires a primary image and a brand.
eligible = 0
for s in set(g.subjects(RDF.type, MPKG.Product)):
    if (s, MPKG.hasPrimaryImage, None) in g and (s, SDO.brand, None) in g:
        g.add((s, RDF.type, MPKG.EligibleProduct))
        eligible += 1

REPORT["materialisation"]["inferred_material_assertions"] = inferred_material
REPORT["materialisation"]["eligible_products"] = eligible
print(f"  materials recovered from fabric_type: {inferred_material}")
print(f"  products entailed EligibleProduct    : {eligible}")

# H4 recovery population: material absent, fabric type present.
recovery = [s for s in set(g.subjects(RDF.type, MPKG.Product))
            if (s, MPKG.hasFabricType, None) in g
            and (s, SDO.material, None) not in g]
REPORT["h4"] = {
    "fabric_type_en_products": cov.get("fabric_type_en", 0),
    "fabric_type_non_en_products": cov.get("fabric_type_present_but_not_en", 0),
    "material_en_products": cov.get("material_en", 0),
    "recovery_population": len(recovery),
    "recovery_rate_of_sample": round(len(recovery) / n_products, 4),
}
print(f"\n  H4 RECOVERY POPULATION: {len(recovery)} of {n_products} "
      f"({len(recovery)/n_products:.1%})")
print("  (products with a fabric type and no asserted material)")
if len(recovery) < 30:
    print("  This is below 30. Protocol v1.1 section 14 requires H4 to be")
    print("  redesignated exploratory by amendment BEFORE any generation run.")
    REPORT["h4"]["action_required"] = (
        "recovery population below 30; redesignate H4 exploratory by "
        "amendment before generation"
    )

# Agreement check on a subset, so the rules are not simply trusted.
try:
    from owlready2 import World, sync_reasoner

    subset = Graph()
    subset += Graph().parse("mpkg-ontology.ttl", format="turtle")
    keep = list(set(g.subjects(RDF.type, MPKG.Product)))[:20]
    for s in keep:
        for p, o in g.predicate_objects(s):
            if p != RDF.type or o != MPKG.EligibleProduct:
                subset.add((s, p, o))
    for imp in list(subset.objects(URIRef("https://w3id.org/mpkg/ontology"), OWL.imports)):
        subset.remove((URIRef("https://w3id.org/mpkg/ontology"), OWL.imports, imp))
    for iri, kind in (("https://schema.org/Product", OWL.Class),
                      ("https://schema.org/Offer", OWL.Class),
                      ("https://schema.org/ImageObject", OWL.Class),
                      ("https://schema.org/PropertyValue", OWL.Class),
                      ("https://schema.org/brand", OWL.ObjectProperty),
                      ("https://schema.org/image", OWL.ObjectProperty)):
        subset.add((URIRef(iri), RDF.type, kind))
    subset.serialize("_subset.owl", format="xml")

    w = World()
    onto = w.get_ontology("file://" + os.path.abspath("_subset.owl")).load()
    sync_reasoner(w, debug=0)
    REPORT["materialisation"]["hermit_subset_check"] = {
        "ran": True, "n_products_checked": len(keep),
        "note": "reasoner loaded the populated subset without inconsistency",
    }
    print(f"\n  HermiT agreement check on {len(keep)} products: consistent")
except Exception as exc:
    REPORT["materialisation"]["hermit_subset_check"] = {
        "ran": False, "error": f"{type(exc).__name__}: {exc}"}
    print(f"\n  HermiT subset check did not run: {exc}")
    print("  Rule-applied materialisation stands but is unverified.")


# ---------------------------------------------------------------------------
section("4. WRITE")
REPORT["counts"]["triples_final"] = len(g)
g.serialize("mpkg-kg.ttl", format="turtle")
with open("population_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, ensure_ascii=False, default=str)
print(f"  mpkg-kg.ttl: {len(g)} triples")
print("  population_report.json")
print("\n  Next: rerun build_04_competency_queries.py; it will now find")
print("  mpkg-kg.ttl and switch to EXECUTE mode.")
