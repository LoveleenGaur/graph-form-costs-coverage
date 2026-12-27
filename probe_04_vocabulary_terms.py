"""
Phase 3a: Vocabulary term reuse verification.

Why this exists
---------------
The protocol commits to reusing schema.org and GoodRelations terms rather than
inventing new ones, and to justifying every new term by naming the existing term
that was considered and found inadequate. That commitment is only meaningful if
the reused terms actually exist with the meanings assumed.

This script does not assume any IRI is correct. It fetches both vocabularies,
then checks each candidate term against what was actually fetched, and reports
its label, comment, domain and range. Terms that do not resolve are reported as
absent so they can be dropped or replaced before the ontology is written.

Run in Colab:
    exec(open('probe_04_vocabulary_terms.py').read())

Output: term_reuse_report.json, term_reuse_table.md
"""

import json
import os
from collections import OrderedDict
from datetime import datetime, timezone

import requests
from rdflib import Graph, RDFS, URIRef, Namespace
from rdflib.namespace import OWL, RDF

WORK = "/content/probe_work"
os.makedirs(WORK, exist_ok=True)

SDO = "https://schema.org/"
SDO_HTTP = "http://schema.org/"
GR = "http://purl.org/goodrelations/v1#"

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "vocabularies": {},
    "terms": OrderedDict(),
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


# ---------------------------------------------------------------------------
# 1. Load GoodRelations (confirmed reachable as RDF/XML in probe_00)
# ---------------------------------------------------------------------------
section("1. GOODRELATIONS")

g_gr = Graph()
try:
    g_gr.parse("http://purl.org/goodrelations/v1", format="xml")
    REPORT["vocabularies"]["goodrelations"] = {
        "source": "http://purl.org/goodrelations/v1",
        "format": "xml",
        "n_triples": len(g_gr),
        "loaded": True,
    }
    print(f"  loaded {len(g_gr)} triples")
except Exception as exc:
    REPORT["vocabularies"]["goodrelations"] = {"loaded": False, "error": str(exc)}
    print(f"  ERROR: {exc}")


# ---------------------------------------------------------------------------
# 2. Load schema.org. The download path is not assumed; candidates are probed.
# ---------------------------------------------------------------------------
section("2. SCHEMA.ORG")

SDO_CANDIDATES = [
    ("https://schema.org/version/latest/schemaorg-current-https.jsonld", "json-ld"),
    ("https://schema.org/version/latest/schemaorg-current-http.jsonld", "json-ld"),
    ("https://schema.org/version/latest/schemaorg-all-https.nt", "nt"),
    ("https://schema.org/docs/developers.html", None),
]

g_sdo = Graph()
sdo_loaded_from = None
for url, fmt in SDO_CANDIDATES:
    if fmt is None:
        # Not a data file. Fetch it only to list what download links it offers.
        try:
            r = requests.get(url, timeout=60)
            import re
            links = re.findall(r'href=["\']([^"\']+)["\']', r.text)
            data_links = [l for l in links
                          if re.search(r"\.(jsonld|nt|ttl|rdf|owl)$", l, re.I)]
            REPORT["vocabularies"].setdefault("schema_org_discovered_links",
                                              data_links[:40])
            print(f"  developer page listed {len(data_links)} data links")
            for l in data_links[:15]:
                print(f"    {l}")
        except Exception as exc:
            print(f"  could not read developer page: {exc}")
        continue

    try:
        print(f"  trying {url}")
        r = requests.head(url, timeout=45, allow_redirects=True)
        if r.status_code >= 400:
            print(f"    HTTP {r.status_code}")
            continue
        g_sdo.parse(url, format=fmt)
        sdo_loaded_from = url
        print(f"    loaded {len(g_sdo)} triples")
        break
    except Exception as exc:
        print(f"    failed: {type(exc).__name__}: {exc}")

REPORT["vocabularies"]["schema_org"] = {
    "source": sdo_loaded_from,
    "n_triples": len(g_sdo),
    "loaded": sdo_loaded_from is not None,
}
if sdo_loaded_from is None:
    print("\n  schema.org could not be loaded from any candidate URL.")
    print("  Check the discovered links above and rerun with a working path.")


# ---------------------------------------------------------------------------
# 3. Candidate terms, grouped by the competency question they would serve
# ---------------------------------------------------------------------------
section("3. CANDIDATE TERMS")

CANDIDATES = [
    # (prefix, local name, what we would use it for, which CQ)
    ("sdo", "Product", "the central class", "CQ1"),
    ("sdo", "name", "product name", "CQ1"),
    ("sdo", "brand", "product to brand", "CQ2"),
    ("sdo", "Brand", "brand as an entity", "CQ2"),
    ("sdo", "category", "product type", "CQ3"),
    ("sdo", "color", "surface colour", "CQ5"),
    ("sdo", "material", "material", "CQ7"),
    ("sdo", "pattern", "pattern", "CQ1"),
    ("sdo", "additionalProperty", "generic typed attribute", "CQ1"),
    ("sdo", "PropertyValue", "typed attribute value", "CQ1"),
    ("sdo", "QuantitativeValue", "value with unit", "CQ18"),
    ("sdo", "weight", "product weight", "CQ18"),
    ("sdo", "width", "width", "CQ18"),
    ("sdo", "height", "height", "CQ18"),
    ("sdo", "depth", "depth", "CQ18"),
    ("sdo", "image", "product image", "CQ11"),
    ("sdo", "ImageObject", "image as an entity", "CQ11"),
    ("sdo", "primaryImageOfPage", "primary image candidate", "CQ11"),
    ("sdo", "productID", "product identifier", "CQ13"),
    ("sdo", "sku", "stock keeping unit", "CQ13"),
    ("sdo", "gtin", "global trade item number", "CQ13"),
    ("sdo", "isVariantOf", "variant relation", "CQ13"),
    ("sdo", "isSimilarTo", "similarity relation", "CQ15"),
    ("sdo", "sameAs", "identity assertion", "CQ15"),
    ("sdo", "Offer", "marketplace listing", "CQ13"),
    ("sdo", "offers", "product to offer", "CQ13"),
    ("sdo", "seller", "offer to seller", "CQ13"),
    ("sdo", "Review", "customer review", "CQ16"),
    ("sdo", "review", "product to review", "CQ16"),
    ("sdo", "reviewBody", "review text", "CQ17"),
    ("sdo", "aggregateRating", "aggregate rating", "CQ16"),
    ("sdo", "model", "model designation", "CQ1"),
    ("sdo", "ProductModel", "model as an entity", "CQ1"),
    ("gr", "ProductOrService", "product superclass", "CQ1"),
    ("gr", "ProductOrServiceModel", "model level", "CQ1"),
    ("gr", "ActualProductOrServiceInstance", "instance level", "CQ1"),
    ("gr", "Offering", "offer", "CQ13"),
    ("gr", "BusinessEntity", "seller", "CQ13"),
    ("gr", "hasBrand", "brand relation", "CQ2"),
    ("gr", "hasManufacturer", "manufacturer relation", "CQ2"),
    ("gr", "color", "colour", "CQ5"),
    ("gr", "hasMakeAndModel", "make and model", "CQ1"),
    ("gr", "QuantitativeValue", "quantity with unit", "CQ18"),
    ("gr", "hasUnitOfMeasurement", "unit", "CQ18"),
    ("gr", "width", "width", "CQ18"),
    ("gr", "depth", "depth", "CQ18"),
    ("gr", "height", "height", "CQ18"),
    ("gr", "weight", "weight", "CQ18"),
    ("gr", "category", "category", "CQ3"),
    ("gr", "description", "description", "CQ1"),
]


def describe(graph, iri):
    """Return what the vocabulary actually says about this IRI, or None."""
    ref = URIRef(iri)
    triples = list(graph.triples((ref, None, None)))
    if not triples:
        return None
    out = {"iri": iri}
    types = [str(o) for s, p, o in triples if p == RDF.type]
    if types:
        out["rdf_type"] = types
    for pred, key in ((RDFS.label, "label"),
                      (RDFS.comment, "comment"),
                      (RDFS.domain, "domain"),
                      (RDFS.range, "range"),
                      (RDFS.subClassOf, "subClassOf"),
                      (RDFS.subPropertyOf, "subPropertyOf")):
        vals = [str(o) for s, p, o in triples if p == pred]
        if vals:
            out[key] = vals if len(vals) > 1 else vals[0]
    # schema.org uses its own domainIncludes / rangeIncludes
    for local, key in (("domainIncludes", "domainIncludes"),
                       ("rangeIncludes", "rangeIncludes")):
        for base in (SDO, SDO_HTTP):
            vals = [str(o) for s, p, o in triples if str(p) == base + local]
            if vals:
                out[key] = vals
                break
    if "comment" in out and isinstance(out["comment"], str):
        out["comment"] = out["comment"][:300]
    return out


found, absent = 0, []
for prefix, local, purpose, cq in CANDIDATES:
    key = f"{prefix}:{local}"
    entry = {"purpose": purpose, "competency_question": cq}

    if prefix == "gr":
        desc = describe(g_gr, GR + local)
    else:
        desc = describe(g_sdo, SDO + local) or describe(g_sdo, SDO_HTTP + local)

    if desc:
        entry["exists"] = True
        entry.update(desc)
        found += 1
        print(f"  OK      {key:32s} -> {desc.get('label', '(no label)')}")
    else:
        entry["exists"] = False
        absent.append(key)
        print(f"  ABSENT  {key:32s} ({purpose})")

    REPORT["terms"][key] = entry

REPORT["summary"] = {
    "n_candidates": len(CANDIDATES),
    "n_found": found,
    "n_absent": len(absent),
    "absent": absent,
}

print(f"\n  {found} of {len(CANDIDATES)} candidate terms verified present")
if absent:
    print(f"  absent: {absent}")
    print("  These must be replaced or explicitly justified as new terms.")


# ---------------------------------------------------------------------------
# 4. Write a table for the manuscript's term-reuse appendix
# ---------------------------------------------------------------------------
section("4. OUTPUT")

lines = [
    "# Vocabulary term reuse",
    "",
    f"Verified {REPORT['generated_utc']}.",
    "",
    "| Term | Exists | Type | Intended use | CQ |",
    "|------|--------|------|--------------|-----|",
]
for key, e in REPORT["terms"].items():
    t = e.get("rdf_type", [""])
    t = (t[0].rsplit("#", 1)[-1].rsplit("/", 1)[-1]) if t else ""
    lines.append(
        f"| `{key}` | {'yes' if e['exists'] else 'NO'} | {t} | "
        f"{e['purpose']} | {e['competency_question']} |"
    )

with open("term_reuse_table.md", "w") as fh:
    fh.write("\n".join(lines) + "\n")
with open("term_reuse_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)

print("  written: term_reuse_report.json")
print("  written: term_reuse_table.md")
