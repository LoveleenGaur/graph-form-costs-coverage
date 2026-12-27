"""
Phase 3c: Ontology evaluation.

Fixes the reasoning failure and runs the two evaluation steps the protocol
requires (Protocol v1.0 section 6.3).

The reasoning failure diagnosed
-------------------------------
build_01 emitted owl:imports pointing at the canonical namespace IRIs. That is
correct for the published ontology. But owlready2 dereferences those IRIs, and
https://schema.org/ serves HTML, so the reasoner aborted before evaluating any
of our axioms. The failure was in import resolution, not in the ontology.

The fix is not to delete the imports. It is to reason over a separate bundle in
which imports are resolved locally:

  - each external vocabulary is tested individually for reasoner-loadability,
    and the outcome is recorded rather than assumed
  - vocabularies that load are merged into the bundle
  - for vocabularies that do not load, a minimal declaration stub is emitted for
    each external IRI our ontology actually references, typed according to how
    our ontology uses it

The published mpkg-ontology.ttl is left untouched. The bundle exists only to
make the consistency claim checkable, and the manuscript states which
vocabularies were merged and which were stubbed.

Output: mpkg-reasoning-bundle.owl, ontology_evaluation_report.json
"""

import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

import requests
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD

ONTOLOGY_TTL = "mpkg-ontology.ttl"
MPKG = "https://w3id.org/mpkg/ontology#"

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "import_resolution": {},
    "declarations_emitted": {},
    "reasoner": {},
    "oops": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


# ---------------------------------------------------------------------------
# 1. Load our ontology and find every external IRI it references
# ---------------------------------------------------------------------------
section("1. LOAD ONTOLOGY")

if not os.path.exists(ONTOLOGY_TTL):
    sys.exit(f"{ONTOLOGY_TTL} not found. Run build_01_ontology.py first.")

g = Graph()
g.parse(ONTOLOGY_TTL, format="turtle")
print(f"  {len(g)} triples")

imports = [str(o) for o in g.objects(URIRef("https://w3id.org/mpkg/ontology"),
                                     OWL.imports)]
print(f"  declares {len(imports)} imports:")
for i in imports:
    print(f"    {i}")

# Vocabulary namespaces we treat as external.
EXTERNAL_PREFIXES = (
    "https://schema.org/",
    "http://purl.org/goodrelations/v1#",
    "http://www.w3.org/ns/prov#",
    "http://www.w3.org/2004/02/skos/core#",
)

# Structural predicates that are not subjects needing declaration.
BUILTIN = ("http://www.w3.org/1999/02/22-rdf-syntax-ns#",
           "http://www.w3.org/2000/01/rdf-schema#",
           "http://www.w3.org/2002/07/owl#",
           "http://www.w3.org/2001/XMLSchema#",
           "http://purl.org/dc/terms/")


def is_external(iri):
    s = str(iri)
    return any(s.startswith(p) for p in EXTERNAL_PREFIXES)


# Classify each external IRI by how OUR ontology uses it.
usage = defaultdict(set)
for s, p, o in g:
    if p == RDFS.subClassOf and is_external(o):
        usage[str(o)].add("class")
    if p == RDFS.range and is_external(o):
        usage[str(o)].add("class")
    if p == RDFS.domain and is_external(o):
        usage[str(o)].add("class")
    if p == OWL.onProperty and is_external(o):
        usage[str(o)].add("property_unknown")
    if p == RDFS.subPropertyOf and is_external(o):
        # inherit the kind of our own subproperty
        kinds = set(g.objects(s, RDF.type))
        if OWL.DatatypeProperty in kinds:
            usage[str(o)].add("datatype_property")
        else:
            usage[str(o)].add("object_property")

print(f"\n  {len(usage)} external IRIs referenced:")
for iri in sorted(usage):
    print(f"    {sorted(usage[iri])[0]:20s} {iri}")


# ---------------------------------------------------------------------------
# 2. Test each vocabulary individually for reasoner-loadability
# ---------------------------------------------------------------------------
section("2. IMPORT RESOLUTION TEST")

# Parseable serialisations, where the canonical IRI does not serve RDF.
SERIALISATIONS = {
    "https://schema.org/": [
        ("https://schema.org/version/latest/schemaorg-current-https.jsonld",
         "json-ld"),
    ],
    "http://purl.org/goodrelations/v1": [
        ("http://purl.org/goodrelations/v1", "xml"),
    ],
    "http://www.w3.org/ns/prov#": [
        ("http://www.w3.org/ns/prov-o#", None),
    ],
    "http://www.w3.org/2004/02/skos/core#": [
        ("http://www.w3.org/2004/02/skos/core#", None),
    ],
}

merged = Graph()
for imp in imports:
    entry = {"canonical_iri": imp, "merged": False}
    for url, fmt in SERIALISATIONS.get(imp, []):
        try:
            tmp = Graph()
            if fmt:
                tmp.parse(url, format=fmt)
            else:
                tmp.parse(url)
            # An OWL DL reasoner needs OWL axioms. Record what we actually got.
            n_owl_class = len(list(tmp.subjects(RDF.type, OWL.Class)))
            n_obj_prop = len(list(tmp.subjects(RDF.type, OWL.ObjectProperty)))
            n_dt_prop = len(list(tmp.subjects(RDF.type, OWL.DatatypeProperty)))
            n_rdf_prop = len(list(tmp.subjects(RDF.type, RDF.Property)))
            entry.update({
                "fetched_from": url,
                "n_triples": len(tmp),
                "n_owl_Class": n_owl_class,
                "n_owl_ObjectProperty": n_obj_prop,
                "n_owl_DatatypeProperty": n_dt_prop,
                "n_rdf_Property": n_rdf_prop,
            })
            # Merge only vocabularies that carry real OWL declarations.
            # A vocabulary published as RDFS with rdf:Property and
            # domainIncludes contributes nothing to DL reasoning and can
            # confuse it, so it is stubbed instead.
            if n_owl_class > 0 or n_obj_prop > 0 or n_dt_prop > 0:
                merged += tmp
                entry["merged"] = True
                entry["decision"] = "merged: carries OWL declarations"
            else:
                entry["decision"] = (
                    "stubbed: no OWL class or property declarations found, "
                    f"only {n_rdf_prop} rdf:Property; not an OWL DL vocabulary"
                )
            print(f"  {imp}")
            print(f"    {entry['decision']} ({len(tmp)} triples)")
            break
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {exc}"
            print(f"  {imp}\n    fetch/parse failed: {exc}")
    REPORT["import_resolution"][imp] = entry

merged_iris = set()
for s in merged.subjects(RDF.type, None):
    merged_iris.add(str(s))


# ---------------------------------------------------------------------------
# 3. Build the reasoning bundle
# ---------------------------------------------------------------------------
section("3. BUILD REASONING BUNDLE")

bundle = Graph()
bundle += g
bundle += merged

# Strip imports so owlready2 does not dereference them again.
for imp in imports:
    bundle.remove((URIRef("https://w3id.org/mpkg/ontology"),
                   OWL.imports, URIRef(imp)))

KIND_TO_TYPE = {
    "class": OWL.Class,
    "object_property": OWL.ObjectProperty,
    "datatype_property": OWL.DatatypeProperty,
    "property_unknown": OWL.ObjectProperty,
}

n_stub = 0
for iri, kinds in usage.items():
    if iri in merged_iris:
        continue
    kind = ("class" if "class" in kinds else
            "datatype_property" if "datatype_property" in kinds else
            "object_property" if "object_property" in kinds else
            "property_unknown")
    bundle.add((URIRef(iri), RDF.type, KIND_TO_TYPE[kind]))
    REPORT["declarations_emitted"][iri] = kind
    n_stub += 1

print(f"  bundle: {len(bundle)} triples")
print(f"  merged vocabulary triples: {len(merged)}")
print(f"  declaration stubs emitted: {n_stub}")

bundle.serialize("mpkg-reasoning-bundle.owl", format="xml")
print("  written: mpkg-reasoning-bundle.owl")


# ---------------------------------------------------------------------------
# 4. HermiT
# ---------------------------------------------------------------------------
section("4. HERMIT")

try:
    from owlready2 import World, sync_reasoner

    path = os.path.abspath("mpkg-reasoning-bundle.owl")
    w = World()
    onto = w.get_ontology("file://" + path).load()
    sync_reasoner(w, debug=0)
    REPORT["reasoner"] = {
        "engine": "HermiT",
        "consistent": True,
        "bundle_triples": len(bundle),
        "classes_loaded": len(list(onto.classes())),
        "object_properties_loaded": len(list(onto.object_properties())),
        "data_properties_loaded": len(list(onto.data_properties())),
    }
    print("  consistent: yes")
    print(f"  classes: {REPORT['reasoner']['classes_loaded']}, "
          f"object properties: {REPORT['reasoner']['object_properties_loaded']}, "
          f"data properties: {REPORT['reasoner']['data_properties_loaded']}")
except Exception as exc:
    REPORT["reasoner"] = {
        "engine": "HermiT",
        "consistent": False,
        "error": f"{type(exc).__name__}: {exc}",
    }
    print(f"  FAILED: {exc}")
    print("  The ontology is NOT certified consistent. Do not proceed to")
    print("  population until this resolves.")


# ---------------------------------------------------------------------------
# 5. OOPS! pitfall scan
# ---------------------------------------------------------------------------
section("5. OOPS! PITFALL SCAN")

# The OOPS! REST contract is not assumed. The request below is attempted and
# the raw response recorded. If it does not succeed, the RDF/XML is written to
# disk for manual submission to the OOPS! web form, and that fact is reported
# rather than the scan being silently skipped.
try:
    rdfxml = g.serialize(format="xml")
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<OOPSRequest>\n"
        "  <OntologyURI></OntologyURI>\n"
        f"  <OntologyContent><![CDATA[{rdfxml}]]></OntologyContent>\n"
        "  <Pitfalls></Pitfalls>\n"
        "  <OutputFormat>RDF/XML</OutputFormat>\n"
        "</OOPSRequest>"
    )
    r = requests.post(
        "https://oops.linkeddata.es/rest",
        data=body.encode("utf-8"),
        headers={"Content-Type": "application/xml"},
        timeout=180,
    )
    REPORT["oops"]["http_status"] = r.status_code
    REPORT["oops"]["response_chars"] = len(r.text)
    if r.status_code == 200 and r.text.strip():
        with open("oops_response.rdf", "w", encoding="utf-8") as fh:
            fh.write(r.text)
        REPORT["oops"]["saved_to"] = "oops_response.rdf"
        # Count pitfall occurrences without assuming a schema.
        low = r.text.lower()
        REPORT["oops"]["mentions_pitfall"] = low.count("pitfall")
        print(f"  HTTP 200, {len(r.text)} chars, "
              f"{low.count('pitfall')} pitfall mentions")
        print("  saved: oops_response.rdf")
    else:
        REPORT["oops"]["note"] = "non-200 or empty; falling back to manual"
        print(f"  HTTP {r.status_code}, falling back to manual submission")
except Exception as exc:
    REPORT["oops"]["error"] = f"{type(exc).__name__}: {exc}"
    print(f"  request failed: {exc}")

if "saved_to" not in REPORT["oops"]:
    with open("mpkg-ontology-for-oops.rdf", "w", encoding="utf-8") as fh:
        fh.write(g.serialize(format="xml"))
    REPORT["oops"]["manual_file"] = "mpkg-ontology-for-oops.rdf"
    REPORT["oops"]["manual_instruction"] = (
        "Upload mpkg-ontology-for-oops.rdf at https://oops.linkeddata.es/ and "
        "save the result. The scan is a protocol requirement and is not "
        "optional."
    )
    print("  written: mpkg-ontology-for-oops.rdf for manual submission")


# ---------------------------------------------------------------------------
section("6. REPORT")
with open("ontology_evaluation_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)
print("  written: ontology_evaluation_report.json")
