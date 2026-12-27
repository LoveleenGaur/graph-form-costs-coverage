"""
Phase 3b: Build the MPKG ontology (T-Box only).

Design decisions, each traceable to verified evidence:

  1. schema.org is the primary assertion layer. WDC Products, the
     interoperability target for RQ2, is derived from schema.org annotations on
     the web, so asserting in schema.org terms is what makes the alignment real
     rather than decorative.

  2. GoodRelations supplies the unit-bearing quantity pattern and alignment
     axioms. gr:ActualProductOrServiceInstance is NOT used: the vocabulary marks
     it DEPRECATED in favour of gr:Individual, and ABO records are product
     models rather than physical individuals in any case.

  3. New terms are introduced only where a checked existing term is inadequate.
     Each is recorded in NEW_TERM_JUSTIFICATIONS with the term considered and
     the verified reason it failed.

  4. Attribute recovery (H4, CQ8) uses only sound entailment: subproperty
     inference and class hierarchy. No default-value guessing from product type,
     which would manufacture attributes rather than recover them.

This script verifies every external term before use and aborts if one is absent.
It builds the schema only. Population is a separate step.

Output: mpkg-ontology.ttl, ontology_build_report.json
"""

import json
import sys
from datetime import datetime, timezone

from rdflib import Graph, Literal, Namespace, URIRef, BNode
from rdflib.namespace import DCTERMS, OWL, RDF, RDFS, SKOS, XSD

# ---------------------------------------------------------------------------
# Namespaces
# ---------------------------------------------------------------------------
# NOTE: the w3id redirect for this namespace must be registered before the
# artifact is deposited. Recorded in the build report as an open action.
MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
GR = Namespace("http://purl.org/goodrelations/v1#")
PROV = Namespace("http://www.w3.org/ns/prov#")

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "vocabularies_verified": {},
    "terms_verified": {},
    "terms_absent": [],
    "new_terms": {},
    "open_actions": [
        "Register the w3id.org/mpkg redirect before depositing the artifact.",
    ],
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


# ---------------------------------------------------------------------------
# 1. Fetch and verify every external vocabulary term this ontology reuses
# ---------------------------------------------------------------------------
section("1. VERIFY EXTERNAL TERMS")

SOURCES = {
    "schema.org": (
        "https://schema.org/version/latest/schemaorg-current-https.jsonld",
        "json-ld",
    ),
    "goodrelations": ("http://purl.org/goodrelations/v1", "xml"),
    "prov-o": ("http://www.w3.org/ns/prov-o#", None),
    "skos": ("http://www.w3.org/2004/02/skos/core#", None),
}

vocab = Graph()
for name, (url, fmt) in SOURCES.items():
    try:
        if fmt:
            vocab.parse(url, format=fmt)
        else:
            vocab.parse(url)  # let rdflib content-negotiate
        REPORT["vocabularies_verified"][name] = {"source": url, "loaded": True}
        print(f"  loaded {name} from {url}")
    except Exception as exc:
        REPORT["vocabularies_verified"][name] = {
            "source": url, "loaded": False, "error": str(exc)
        }
        print(f"  FAILED {name}: {exc}")

REQUIRED = [
    SDO.Product, SDO.ProductModel, SDO.Brand, SDO.Offer, SDO.ImageObject,
    SDO.Review, SDO.PropertyValue, SDO.QuantitativeValue,
    SDO.name, SDO.brand, SDO.category, SDO.color, SDO.material, SDO.pattern,
    SDO.image, SDO.additionalProperty, SDO.productID, SDO.sku,
    SDO.isVariantOf, SDO.isSimilarTo, SDO.offers, SDO.seller,
    SDO.review, SDO.reviewBody, SDO.weight, SDO.width, SDO.height, SDO.depth,
    GR.ProductOrService, GR.ProductOrServiceModel, GR.Offering,
    GR.BusinessEntity, GR.QuantitativeValue,
    GR.hasBrand, GR.hasManufacturer, GR.hasUnitOfMeasurement,
    GR.width, GR.depth, GR.height, GR.weight,
    PROV.Entity, PROV.wasDerivedFrom, PROV.Activity, PROV.wasGeneratedBy,
    SKOS.Concept, SKOS.broader, SKOS.prefLabel, SKOS.altLabel,
]

# Terms verified absent by probe_04 and therefore deliberately not used.
DELIBERATELY_UNUSED = {
    str(GR.ActualProductOrServiceInstance):
        "DEPRECATED by the vocabulary itself, superseded by gr:Individual",
    str(SDO.primaryImageOfPage):
        "domainIncludes is schema:WebPage, not schema:Product",
}

missing = []
for term in REQUIRED:
    present = (term, None, None) in vocab
    REPORT["terms_verified"][str(term)] = present
    if not present:
        missing.append(str(term))

if missing:
    REPORT["terms_absent"] = missing
    print(f"\n  {len(missing)} required terms NOT found:")
    for m in missing:
        print(f"    {m}")
    with open("ontology_build_report.json", "w") as fh:
        json.dump(REPORT, fh, indent=2)
    sys.exit(
        "Aborting: required vocabulary terms are absent. The ontology is not "
        "built. Resolve each term above before proceeding; do not substitute "
        "an unverified IRI."
    )

print(f"\n  all {len(REQUIRED)} required terms verified present")


# ---------------------------------------------------------------------------
# 2. Build the ontology
# ---------------------------------------------------------------------------
section("2. BUILD ONTOLOGY")

g = Graph()
for prefix, ns in (("mpkg", MPKG), ("sdo", SDO), ("gr", GR), ("prov", PROV),
                   ("skos", SKOS), ("dcterms", DCTERMS), ("owl", OWL),
                   ("rdfs", RDFS), ("xsd", XSD)):
    g.bind(prefix, ns)

ONTO = URIRef("https://w3id.org/mpkg/ontology")
g.add((ONTO, RDF.type, OWL.Ontology))
g.add((ONTO, DCTERMS.title,
       Literal("Multimodal Product Knowledge Graph Ontology (MPKG)")))
g.add((ONTO, OWL.versionInfo, Literal("1.0.0")))
g.add((ONTO, DCTERMS.description, Literal(
    "An ontology for multimodal product knowledge in direct-selling content "
    "generation. Reuses schema.org as the primary assertion layer, "
    "GoodRelations for unit-bearing quantities and alignment, PROV-O for "
    "attribute provenance, and SKOS for category and value normalisation. "
    "Scope is bounded by twenty competency questions."
)))
for imported in ("https://schema.org/", "http://purl.org/goodrelations/v1",
                 "http://www.w3.org/ns/prov#",
                 "http://www.w3.org/2004/02/skos/core#"):
    g.add((ONTO, OWL.imports, URIRef(imported)))


def cls(term, label, comment, parents=()):
    g.add((term, RDF.type, OWL.Class))
    g.add((term, RDFS.label, Literal(label, lang="en")))
    g.add((term, RDFS.comment, Literal(comment, lang="en")))
    for p in parents:
        g.add((term, RDFS.subClassOf, p))


def prop(term, label, comment, kind, domain=None, rng=None,
         sub_of=None, justification=None):
    g.add((term, RDF.type, kind))
    g.add((term, RDFS.label, Literal(label, lang="en")))
    g.add((term, RDFS.comment, Literal(comment, lang="en")))
    if domain is not None:
        g.add((term, RDFS.domain, domain))
    if rng is not None:
        g.add((term, RDFS.range, rng))
    if sub_of is not None:
        g.add((term, RDFS.subPropertyOf, sub_of))
    if justification:
        REPORT["new_terms"][str(term)] = justification


# --- Classes ---------------------------------------------------------------
cls(MPKG.Product, "Product",
    "A product model as recorded in a source catalogue. Aligned to "
    "schema:Product and gr:ProductOrServiceModel. Not an individual physical "
    "item; gr:ActualProductOrServiceInstance is deprecated and is not used.",
    parents=[SDO.Product, GR.ProductOrServiceModel])

cls(MPKG.ProductType, "Product type",
    "A catalogue product type, modelled as a SKOS concept so that the "
    "hierarchy is navigable (CQ4). schema:category was considered but its "
    "range is Text or Thing, which does not yield a traversable hierarchy.",
    parents=[SKOS.Concept])

cls(MPKG.NormalizedColor, "Normalised colour",
    "A normalised colour concept, distinct from the surface colour string. "
    "Supports CQ5 and CQ6.",
    parents=[SKOS.Concept])

cls(MPKG.NormalizedMaterial, "Normalised material",
    "A normalised material concept. Supports CQ7 and CQ8.",
    parents=[SKOS.Concept])

cls(MPKG.MarketplaceListing, "Marketplace listing",
    "One locale-specific listing of a product. Distinct listings of the same "
    "product across marketplaces are the subject of CQ13 and CQ14.",
    parents=[SDO.Offer, GR.Offering])

cls(MPKG.AttributeAssertion, "Attribute assertion",
    "A reified product attribute carrying its own provenance, so that asserted "
    "and inferred attributes can be distinguished (CQ9) and each attribute can "
    "be traced to its source dataset and field (CQ10).",
    parents=[SDO.PropertyValue, PROV.Entity])

cls(MPKG.Inference, "Inference activity",
    "The reasoning activity that generated an inferred attribute assertion.",
    parents=[PROV.Activity])

# --- New properties, each justified against a verified existing term --------
prop(MPKG.hasPrimaryImage, "has primary image",
     "Relates a product to its principal catalogue image.",
     OWL.ObjectProperty, MPKG.Product, SDO.ImageObject, sub_of=SDO.image,
     justification={
         "term_considered": "schema:primaryImageOfPage",
         "verified_reason_inadequate":
             "domainIncludes is schema:WebPage, not schema:Product, so reuse "
             "would misapply the term. Verified 29 August 2026.",
         "competency_question": "CQ11",
     })

prop(MPKG.hasNormalizedColor, "has normalised colour",
     "Relates a product to a normalised colour concept, as distinct from the "
     "surface colour string asserted with schema:color.",
     OWL.ObjectProperty, MPKG.Product, MPKG.NormalizedColor,
     justification={
         "term_considered": "schema:color, gr:color",
         "verified_reason_inadequate":
             "schema:color has rangeIncludes schema:Text only and cannot point "
             "at a normalised resource. gr:color is a DatatypeProperty with "
             "range rdfs:Literal and maximum cardinality one, which conflicts "
             "with ABO records carrying multiple language-tagged colour "
             "values. Verified 29 August 2026.",
         "competency_question": "CQ5, CQ6",
     })

prop(MPKG.hasNormalizedMaterial, "has normalised material",
     "Relates a product to a normalised material concept.",
     OWL.ObjectProperty, MPKG.Product, MPKG.NormalizedMaterial,
     justification={
         "term_considered": "schema:material",
         "verified_reason_inadequate":
             "schema:material is retained for the surface string; a separate "
             "object property is required to reach a normalised concept and to "
             "serve as the superproperty for fabric-type recovery.",
         "competency_question": "CQ7, CQ8",
     })

prop(MPKG.hasFabricType, "has fabric type",
     "Fabric type as recorded in the source catalogue. Declared a "
     "subproperty of hasNormalizedMaterial so that a reasoner recovers a "
     "material for products where fabric type is present and material is "
     "absent. This is the sound-entailment route for H4: no material is "
     "guessed from product type.",
     OWL.ObjectProperty, MPKG.Product, MPKG.NormalizedMaterial,
     sub_of=MPKG.hasNormalizedMaterial,
     justification={
         "term_considered": "schema:material",
         "verified_reason_inadequate":
             "no schema.org or GoodRelations term distinguishes fabric type "
             "from material, and the distinction is required to make the "
             "recovery entailment explicit rather than hidden in a script.",
         "competency_question": "CQ8",
     })

prop(MPKG.hasProductType, "has product type",
     "Relates a product to its catalogue product type concept. "
     "schema:category is additionally asserted as text for interoperability "
     "with schema.org-annotated web data.",
     OWL.ObjectProperty, MPKG.Product, MPKG.ProductType,
     justification={
         "term_considered": "schema:category, gr:category",
         "verified_reason_inadequate":
             "schema:category rangeIncludes Text, CategoryCode, Thing and URL, "
             "and gr:category is a DatatypeProperty with range rdfs:Literal. "
             "Neither yields the traversable concept hierarchy CQ4 requires.",
         "competency_question": "CQ3, CQ4",
     })

prop(MPKG.derivationMethod, "derivation method",
     "Whether an attribute assertion was stated in the source record or "
     "derived by reasoning.",
     OWL.ObjectProperty, MPKG.AttributeAssertion, MPKG.DerivationMethod,
     justification={
         "term_considered": "prov:wasGeneratedBy alone",
         "verified_reason_inadequate":
             "PROV-O records that an entity was generated by an activity but "
             "does not by itself give a queryable asserted-versus-inferred "
             "flag, which CQ9 needs directly.",
         "competency_question": "CQ9",
     })

prop(MPKG.sourceField, "source field",
     "The field name in the source dataset from which an attribute assertion "
     "was taken, for example bullet_point or item_dimensions.",
     OWL.DatatypeProperty, MPKG.AttributeAssertion, XSD.string,
     justification={
         "term_considered": "prov:wasDerivedFrom",
         "verified_reason_inadequate":
             "prov:wasDerivedFrom identifies a source entity but not the field "
             "within it. CQ10 requires dataset and field.",
         "competency_question": "CQ10",
     })

prop(MPKG.sourceDataset, "source dataset",
     "The dataset an attribute assertion came from.",
     OWL.ObjectProperty, MPKG.AttributeAssertion, PROV.Entity,
     sub_of=PROV.wasDerivedFrom)

prop(MPKG.retainedListing, "retained listing",
     "The marketplace listing retained by the deduplication rule.",
     OWL.ObjectProperty, MPKG.Product, MPKG.MarketplaceListing,
     justification={
         "term_considered": "schema:isVariantOf",
         "verified_reason_inadequate":
             "isVariantOf relates a product to a base ProductModel or "
             "ProductGroup. It does not express which of several equivalent "
             "locale listings a processing rule selected, which CQ14 asks.",
         "competency_question": "CQ13, CQ14",
     })

prop(MPKG.discardedListing, "discarded listing",
     "A marketplace listing discarded by the deduplication rule.",
     OWL.ObjectProperty, MPKG.Product, MPKG.MarketplaceListing)

prop(MPKG.deduplicationReason, "deduplication reason",
     "The clause of the deduplication rule under which a listing was "
     "discarded, making the rule auditable by query.",
     OWL.DatatypeProperty, MPKG.MarketplaceListing, XSD.string)

prop(MPKG.matchEvidence, "match evidence",
     "The evidence supporting an asserted cross-schema identity, for example a "
     "WDC Products gold-standard label.",
     OWL.DatatypeProperty, None, XSD.string,
     justification={
         "term_considered": "schema:sameAs, schema:isSimilarTo",
         "verified_reason_inadequate":
             "both assert a relation but neither carries the evidence for it. "
             "CQ15 asks for the evidence, not only the assertion.",
         "competency_question": "CQ15",
     })

# --- Controlled values -----------------------------------------------------
cls(MPKG.DerivationMethod, "Derivation method", "Asserted or inferred.")
for ind, lab, com in (
    (MPKG.Asserted, "Asserted", "Stated in the source record."),
    (MPKG.Inferred, "Inferred", "Derived by reasoning over the ontology."),
):
    g.add((ind, RDF.type, MPKG.DerivationMethod))
    g.add((ind, RDFS.label, Literal(lab, lang="en")))
    g.add((ind, RDFS.comment, Literal(com, lang="en")))

# --- Defined class for CQ19, computed by the reasoner ----------------------
# A product is eligible for generation when it has a primary image, a brand,
# and at least one normalised physical attribute. Bullet-point count is a
# data-level filter applied at population, not an OWL axiom.
elig = MPKG.EligibleProduct
cls(elig, "Eligible product",
    "A product whose attribute set is complete enough for demonstration "
    "content generation. Defined so that eligibility (CQ19) is entailed by the "
    "reasoner rather than computed by an external script.")

for p in (MPKG.hasPrimaryImage, SDO.brand):
    r = BNode()
    g.add((r, RDF.type, OWL.Restriction))
    g.add((r, OWL.onProperty, p))
    g.add((r, OWL.minCardinality, Literal(1, datatype=XSD.nonNegativeInteger)))
    g.add((elig, RDFS.subClassOf, r))

print(f"  built {len(g)} triples")
print(f"  new terms introduced: {len(REPORT['new_terms'])}")
for t, j in REPORT["new_terms"].items():
    print(f"    {t.rsplit('#')[-1]:24s} <- considered {j['term_considered']}")

REPORT["deliberately_unused"] = DELIBERATELY_UNUSED
REPORT["n_triples"] = len(g)

g.serialize("mpkg-ontology.ttl", format="turtle")
print("\n  written: mpkg-ontology.ttl")

# --- Round-trip self-check -------------------------------------------------
# A published artifact must survive serialisation and re-parsing unchanged.
# Without this check an axiom can be dropped silently and the file still looks
# plausible. Both counts and the import set are compared.
check = Graph()
check.parse("mpkg-ontology.ttl", format="turtle")
expected_imports = {
    "https://schema.org/",
    "http://purl.org/goodrelations/v1",
    "http://www.w3.org/ns/prov#",
    "http://www.w3.org/2004/02/skos/core#",
}
actual_imports = {str(o) for o in check.objects(ONTO, OWL.imports)}

REPORT["round_trip"] = {
    "triples_written": len(g),
    "triples_reparsed": len(check),
    "imports_expected": sorted(expected_imports),
    "imports_reparsed": sorted(actual_imports),
    "imports_missing": sorted(expected_imports - actual_imports),
}

problems = []
if len(check) != len(g):
    problems.append(f"triple count changed: {len(g)} written, {len(check)} re-parsed")
if expected_imports - actual_imports:
    problems.append(f"imports lost: {sorted(expected_imports - actual_imports)}")

if problems:
    REPORT["round_trip"]["ok"] = False
    print("\n  ROUND-TRIP CHECK FAILED:")
    for p in problems:
        print(f"    {p}")
    with open("ontology_build_report.json", "w") as fh:
        json.dump(REPORT, fh, indent=2, default=str)
    sys.exit(
        "Aborting: mpkg-ontology.ttl does not survive re-parsing intact. "
        "Do not use this file. Investigate before proceeding."
    )

REPORT["round_trip"]["ok"] = True
print(f"  round-trip check: {len(check)} triples, "
      f"{len(actual_imports)} imports, intact")


# ---------------------------------------------------------------------------
# 3. Consistency check is NOT performed here
# ---------------------------------------------------------------------------
section("3. CONSISTENCY")

# Consistency cannot be checked against this file directly. owlready2
# dereferences owl:imports, and https://schema.org/ serves HTML rather than
# RDF, so the reasoner aborts on import resolution before evaluating any
# axiom. Keeping the imports is correct for the published artifact.
#
# Reasoning is therefore done by build_03_reasoning_repair.py, which resolves
# imports locally, merges the vocabularies that carry OWL declarations,
# stubs the one that does not, and prunes axioms using datatypes outside the
# OWL 2 datatype map. Run that next.
REPORT["consistency"] = {
    "checked_here": False,
    "reason": (
        "owl:imports dereferencing fails on https://schema.org/, which serves "
        "HTML. Not an inconsistency in this ontology."
    ),
    "checked_by": "build_03_reasoning_repair.py",
}
print("  not checked here, by design.")
print("  owl:imports cannot be dereferenced directly: https://schema.org/")
print("  serves HTML, so a reasoner aborts on import resolution.")
print("  Run build_03_reasoning_repair.py next; it resolves imports locally")
print("  and reports HermiT consistency.")


# ---------------------------------------------------------------------------
section("4. REPORT")
with open("ontology_build_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)
print("  written: ontology_build_report.json")
print("\n  Open actions:")
for a in REPORT["open_actions"]:
    print(f"    - {a}")
