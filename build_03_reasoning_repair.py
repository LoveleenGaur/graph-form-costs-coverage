"""
Phase 3d: Reasoning repair by scope-limited module extraction.

The problem
-----------
build_02 merged GoodRelations, PROV-O and SKOS into the reasoning bundle. That
succeeded, but HermiT then rejected the bundle:

    The datatype 'http://www.w3.org/2001/XMLSchema#time' is not part of the
    OWL 2 datatype map

xsd:time enters through GoodRelations, which uses it on opening-hours
properties. Those axioms describe when a business is open. They are irrelevant
to all twenty competency questions, and they are not part of anything this
ontology asserts. Merging the full vocabulary pulled them in as collateral.

The approach
------------
Reason over a scope-limited module rather than the full vocabularies. Axioms
that use a datatype outside the OWL 2 datatype map are removed, together with
the blank-node restriction structures that contain them.

The set of offending datatypes is NOT hardcoded from memory. HermiT names the
datatype it rejects; the script parses that name from the error, prunes it,
and retries. This means the pruning is driven by the reasoner's own profile
rather than by an assumption about what the OWL 2 datatype map contains.

Every pruned axiom is counted and its subject property recorded, so the
manuscript can state exactly what was removed and why.

The published mpkg-ontology.ttl is never modified.

Output: mpkg-reasoning-bundle.owl, reasoning_repair_report.json
"""

import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone

import requests
from rdflib import BNode, Graph, URIRef
from rdflib.namespace import OWL, RDF, RDFS

ONTOLOGY_TTL = "mpkg-ontology.ttl"
ONTO_IRI = URIRef("https://w3id.org/mpkg/ontology")
MAX_PRUNE_ROUNDS = 12

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "merged": {},
    "pruning_rounds": [],
    "pruned_datatypes": [],
    "reasoner": {},
    "oops": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


# ---------------------------------------------------------------------------
# Blank-node closure removal
# ---------------------------------------------------------------------------
def remove_bnode_closure(g, node, seen=None):
    """Remove a blank node and everything hanging off it, plus references to it."""
    if seen is None:
        seen = set()
    if node in seen:
        return 0
    seen.add(node)
    removed = 0
    for p, o in list(g.predicate_objects(node)):
        if isinstance(o, BNode):
            removed += remove_bnode_closure(g, o, seen)
        g.remove((node, p, o))
        removed += 1
    for s, p in list(g.subject_predicates(node)):
        g.remove((s, p, node))
        removed += 1
    return removed


def prune_datatype(g, dt):
    """Remove every axiom that mentions this datatype. Returns (n_triples, subjects)."""
    dt = URIRef(dt)
    removed = 0
    touched = []
    # Any triple with the datatype as object, in any position of a data range.
    for s, p in list(g.subject_predicates(dt)):
        touched.append(str(s) if not isinstance(s, BNode) else "_:bnode")
        if isinstance(s, BNode):
            removed += remove_bnode_closure(g, s)
        else:
            g.remove((s, p, dt))
            removed += 1
    # Typed literals carrying the datatype.
    for s, p, o in list(g):
        if getattr(o, "datatype", None) == dt:
            g.remove((s, p, o))
            removed += 1
            touched.append(str(s))
    return removed, touched


# ---------------------------------------------------------------------------
# 1. Rebuild the bundle
# ---------------------------------------------------------------------------
section("1. REBUILD BUNDLE")

if not os.path.exists(ONTOLOGY_TTL):
    sys.exit(f"{ONTOLOGY_TTL} not found.")

g = Graph()
g.parse(ONTOLOGY_TTL, format="turtle")
print(f"  mpkg ontology: {len(g)} triples")

SERIALISATIONS = {
    "http://purl.org/goodrelations/v1": ("http://purl.org/goodrelations/v1", "xml"),
    "http://www.w3.org/ns/prov#": ("http://www.w3.org/ns/prov-o#", None),
    "http://www.w3.org/2004/02/skos/core#":
        ("http://www.w3.org/2004/02/skos/core#", None),
    # schema.org is deliberately NOT merged: verified to contain zero OWL class
    # or property declarations (1,676 rdf:Property), so it contributes nothing
    # to DL reasoning. It is aligned, not imported for reasoning.
}

bundle = Graph()
bundle += g

for iri, (url, fmt) in SERIALISATIONS.items():
    try:
        tmp = Graph()
        tmp.parse(url, format=fmt) if fmt else tmp.parse(url)
        bundle += tmp
        REPORT["merged"][iri] = {"fetched_from": url, "n_triples": len(tmp)}
        print(f"  merged {iri}: {len(tmp)} triples")
    except Exception as exc:
        REPORT["merged"][iri] = {"error": f"{type(exc).__name__}: {exc}"}
        print(f"  FAILED {iri}: {exc}")

for imp in list(bundle.objects(ONTO_IRI, OWL.imports)):
    bundle.remove((ONTO_IRI, OWL.imports, imp))

# Declaration stubs for external IRIs we reference but did not merge.
STUBS = {
    "https://schema.org/Product": OWL.Class,
    "https://schema.org/Offer": OWL.Class,
    "https://schema.org/ImageObject": OWL.Class,
    "https://schema.org/PropertyValue": OWL.Class,
    "https://schema.org/brand": OWL.ObjectProperty,
    "https://schema.org/image": OWL.ObjectProperty,
}
for iri, kind in STUBS.items():
    bundle.add((URIRef(iri), RDF.type, kind))

REPORT["bundle_triples_before_pruning"] = len(bundle)
print(f"\n  bundle before pruning: {len(bundle)} triples")


# ---------------------------------------------------------------------------
# 2. Reason, and prune whatever datatype HermiT names, then retry
# ---------------------------------------------------------------------------
section("2. REASON WITH ADAPTIVE PRUNING")

DT_PATTERN = re.compile(r"datatype '([^']+)'")


def try_reason(graph, path="mpkg-reasoning-bundle.owl"):
    graph.serialize(path, format="xml")
    from owlready2 import World, sync_reasoner
    w = World()
    onto = w.get_ontology("file://" + os.path.abspath(path)).load()
    sync_reasoner(w, debug=0)
    return {
        "classes": len(list(onto.classes())),
        "object_properties": len(list(onto.object_properties())),
        "data_properties": len(list(onto.data_properties())),
    }


consistent = False
for rnd in range(1, MAX_PRUNE_ROUNDS + 1):
    try:
        stats = try_reason(bundle)
        REPORT["reasoner"] = {"engine": "HermiT", "consistent": True, **stats}
        consistent = True
        print(f"  round {rnd}: consistent")
        print(f"    classes {stats['classes']}, "
              f"object properties {stats['object_properties']}, "
              f"data properties {stats['data_properties']}")
        break
    except Exception as exc:
        msg = str(exc)
        m = DT_PATTERN.search(msg)
        if not m:
            REPORT["reasoner"] = {
                "engine": "HermiT", "consistent": False,
                "error": msg[:1500],
                "note": "not a datatype-profile error; pruning cannot fix this",
            }
            print(f"  round {rnd}: failure is NOT a datatype issue. Stopping.")
            print(f"    {msg[:400]}")
            break
        dt = m.group(1)
        n_removed, touched = prune_datatype(bundle, dt)
        subj = Counter(touched)
        REPORT["pruning_rounds"].append({
            "round": rnd,
            "datatype": dt,
            "triples_removed": n_removed,
            "subjects_touched": dict(subj.most_common(12)),
            "bundle_size_after": len(bundle),
        })
        REPORT["pruned_datatypes"].append(dt)
        print(f"  round {rnd}: HermiT rejected {dt}")
        print(f"    pruned {n_removed} triples, bundle now {len(bundle)}")

REPORT["bundle_triples_after_pruning"] = len(bundle)

if not consistent:
    print("\n  NOT consistent. Do not proceed to population.")
else:
    print(f"\n  pruned datatypes: {REPORT['pruned_datatypes'] or 'none'}")
    print("  written: mpkg-reasoning-bundle.owl")


# ---------------------------------------------------------------------------
# 3. Confirm pruning did not touch our own ontology
# ---------------------------------------------------------------------------
section("3. INTEGRITY CHECK")

original = Graph()
original.parse(ONTOLOGY_TTL, format="turtle")
lost = [t for t in original if t not in bundle
        and t[1] != OWL.imports]
REPORT["mpkg_triples_lost_to_pruning"] = len(lost)
print(f"  mpkg triples absent from bundle after pruning: {len(lost)}")
for t in lost[:10]:
    print(f"    {t}")
if lost:
    print("  WARNING: pruning removed part of our own ontology. Investigate.")
else:
    print("  our ontology is intact; only imported vocabulary axioms were pruned")


# ---------------------------------------------------------------------------
# 4. OOPS!, with the response body actually inspected
# ---------------------------------------------------------------------------
section("4. OOPS! PITFALL SCAN")

# build_02 got HTTP 200 with 526 characters and zero pitfall mentions, which
# suggests the request was accepted but the payload was not understood. Print
# the body so we can see what OOPS! actually said rather than guessing.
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
try:
    r = requests.post("https://oops.linkeddata.es/rest",
                      data=body.encode("utf-8"),
                      headers={"Content-Type": "application/xml"},
                      timeout=180)
    REPORT["oops"] = {"http_status": r.status_code,
                      "response_chars": len(r.text),
                      "response_head": r.text[:600]}
    print(f"  HTTP {r.status_code}, {len(r.text)} chars")
    print("  ---- response begins ----")
    print(r.text[:600])
    print("  ---- response ends ----")
    with open("oops_response.rdf", "w", encoding="utf-8") as fh:
        fh.write(r.text)
except Exception as exc:
    REPORT["oops"] = {"error": f"{type(exc).__name__}: {exc}"}
    print(f"  request failed: {exc}")

with open("mpkg-ontology-for-oops.rdf", "w", encoding="utf-8") as fh:
    fh.write(rdfxml)
print("\n  written: mpkg-ontology-for-oops.rdf")
print("  If the response above is not a pitfall report, upload that file at")
print("  https://oops.linkeddata.es/ and save the result. The scan is a")
print("  protocol requirement and is not optional.")


# ---------------------------------------------------------------------------
section("5. REPORT")
with open("reasoning_repair_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)
print("  written: reasoning_repair_report.json")
