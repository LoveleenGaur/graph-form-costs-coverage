"""
Phase 3e: Competency question queries and coverage runner.

One SPARQL query per competency question from COMPETENCY_QUESTIONS_v1.md.
Every query uses only terms present in mpkg-ontology.ttl or in the three
vocabularies verified as merged (GoodRelations, PROV-O, SKOS) plus schema.org
terms verified present in probe_04.

The runner has two modes, chosen automatically:

  SYNTAX mode   - no populated graph on disk. Every query is compiled to check
                  it parses and references only known prefixes. Result counts
                  are not meaningful and are reported as null.

  EXECUTE mode  - a populated graph is present. Queries run against it and
                  result counts are recorded.

Protocol v1.0 section 6.3 requires reporting the proportion of competency
questions the ontology can answer AND the list of those it cannot. A query
that compiles but returns zero rows on a populated graph is an unmet
competency question, not a pass. The runner distinguishes the two.

Output: cq_coverage_report.json
"""

import json
import os
import sys
from datetime import datetime, timezone

from rdflib import Graph
from rdflib.plugins.sparql import prepareQuery

ONTOLOGY_TTL = "mpkg-ontology.ttl"
POPULATED_CANDIDATES = ["mpkg-kg.ttl", "mpkg-kg-inferred.ttl", "mpkg-graph.ttl"]

PREFIXES = """
PREFIX mpkg: <https://w3id.org/mpkg/ontology#>
PREFIX sdo:  <https://schema.org/>
PREFIX gr:   <http://purl.org/goodrelations/v1#>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX owl:  <http://www.w3.org/2002/07/owl#>
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
"""

# Queries that take a subject are written with an unbound variable and a LIMIT
# so they run without parameters. Bind ?product or ?type to parameterise.
QUERIES = {

"CQ1": ("What attributes are asserted for a given product?", """
SELECT ?product ?propertyName ?value ?derivation
WHERE {
  ?product a mpkg:Product ;
           sdo:additionalProperty ?assertion .
  ?assertion a mpkg:AttributeAssertion ;
             sdo:name ?propertyName ;
             sdo:value ?value .
  OPTIONAL { ?assertion mpkg:derivationMethod ?derivation }
}
ORDER BY ?product ?propertyName
LIMIT 200
"""),

"CQ2": ("What is the brand of a product, and which products share it?", """
SELECT ?brand (COUNT(DISTINCT ?product) AS ?nProducts)
WHERE {
  ?product a mpkg:Product ;
           sdo:brand ?brand .
}
GROUP BY ?brand
ORDER BY DESC(?nProducts)
LIMIT 100
"""),

"CQ3": ("Which products belong to a given product type?", """
SELECT ?type ?typeLabel (COUNT(DISTINCT ?product) AS ?nProducts)
WHERE {
  ?product a mpkg:Product ;
           mpkg:hasProductType ?type .
  OPTIONAL { ?type skos:prefLabel ?typeLabel }
}
GROUP BY ?type ?typeLabel
ORDER BY DESC(?nProducts)
LIMIT 100
"""),

"CQ4": ("Parent category and sibling types of a product type.", """
SELECT ?type ?parent ?sibling
WHERE {
  ?type a mpkg:ProductType ;
        skos:broader ?parent .
  ?sibling skos:broader ?parent .
  FILTER (?sibling != ?type)
}
ORDER BY ?parent ?type
LIMIT 200
"""),

"CQ5": ("Which products have a given normalised colour?", """
SELECT ?colour ?colourLabel (COUNT(DISTINCT ?product) AS ?nProducts)
WHERE {
  ?product a mpkg:Product ;
           mpkg:hasNormalizedColor ?colour .
  OPTIONAL { ?colour skos:prefLabel ?colourLabel }
}
GROUP BY ?colour ?colourLabel
ORDER BY DESC(?nProducts)
LIMIT 100
"""),

"CQ6": ("Which surface colour strings map to the same normalised colour?", """
SELECT ?colour ?colourLabel (COUNT(DISTINCT ?surface) AS ?nSurfaceForms)
       (GROUP_CONCAT(DISTINCT ?surface; separator=" | ") AS ?forms)
WHERE {
  ?product mpkg:hasNormalizedColor ?colour ;
           sdo:color ?surface .
  OPTIONAL { ?colour skos:prefLabel ?colourLabel }
}
GROUP BY ?colour ?colourLabel
HAVING (COUNT(DISTINCT ?surface) > 1)
ORDER BY DESC(?nSurfaceForms)
LIMIT 100
"""),

"CQ7": ("What material is a product made of, and which share it?", """
SELECT ?material ?materialLabel (COUNT(DISTINCT ?product) AS ?nProducts)
WHERE {
  ?product a mpkg:Product ;
           mpkg:hasNormalizedMaterial ?material .
  OPTIONAL { ?material skos:prefLabel ?materialLabel }
}
GROUP BY ?material ?materialLabel
ORDER BY DESC(?nProducts)
LIMIT 100
"""),

# H4. Recovery via the hasFabricType subproperty entailment. Requires the
# graph to have been materialised by the reasoner, otherwise returns nothing.
"CQ8": ("Products with no asserted material but a material derived by reasoning.", """
SELECT ?product ?derivedMaterial
WHERE {
  ?product a mpkg:Product ;
           mpkg:hasNormalizedMaterial ?derivedMaterial .
  FILTER NOT EXISTS { ?product sdo:material ?assertedMaterial }
  FILTER EXISTS { ?product mpkg:hasFabricType ?fabric }
}
ORDER BY ?product
LIMIT 200
"""),

"CQ9": ("For a product, which attributes are asserted and which inferred?", """
SELECT ?derivation (COUNT(?assertion) AS ?nAssertions)
       (COUNT(DISTINCT ?product) AS ?nProducts)
WHERE {
  ?product sdo:additionalProperty ?assertion .
  ?assertion mpkg:derivationMethod ?derivation .
}
GROUP BY ?derivation
ORDER BY DESC(?nAssertions)
"""),

"CQ10": ("Provenance of each asserted attribute: dataset and field.", """
SELECT ?dataset ?sourceField (COUNT(?assertion) AS ?nAssertions)
WHERE {
  ?assertion a mpkg:AttributeAssertion ;
             mpkg:sourceField ?sourceField .
  OPTIONAL { ?assertion mpkg:sourceDataset ?dataset }
}
GROUP BY ?dataset ?sourceField
ORDER BY DESC(?nAssertions)
LIMIT 100
"""),

"CQ11": ("Which images belong to a product, and which is primary?", """
SELECT ?product ?primary (COUNT(DISTINCT ?other) AS ?nAdditional)
WHERE {
  ?product a mpkg:Product ;
           mpkg:hasPrimaryImage ?primary .
  OPTIONAL {
    ?product sdo:image ?other .
    FILTER (?other != ?primary)
  }
}
GROUP BY ?product ?primary
LIMIT 200
"""),

"CQ12": ("Which products have more than one image?", """
SELECT ?product (COUNT(DISTINCT ?image) AS ?nImages)
WHERE {
  ?product a mpkg:Product ;
           sdo:image ?image .
}
GROUP BY ?product
HAVING (COUNT(DISTINCT ?image) > 1)
ORDER BY DESC(?nImages)
LIMIT 200
"""),

"CQ13": ("Which listings denote the same product across marketplaces?", """
SELECT ?product (COUNT(DISTINCT ?listing) AS ?nListings)
       (GROUP_CONCAT(DISTINCT ?domain; separator=" | ") AS ?domains)
WHERE {
  ?product a mpkg:Product .
  { ?product mpkg:retainedListing ?listing }
  UNION
  { ?product mpkg:discardedListing ?listing }
  OPTIONAL { ?listing sdo:name ?domain }
}
GROUP BY ?product
HAVING (COUNT(DISTINCT ?listing) > 1)
ORDER BY DESC(?nListings)
LIMIT 200
"""),

"CQ14": ("Which listing was retained, which discarded, and on what ground?", """
SELECT ?product ?retained ?discarded ?reason
WHERE {
  ?product mpkg:retainedListing ?retained ;
           mpkg:discardedListing ?discarded .
  OPTIONAL { ?discarded mpkg:deduplicationReason ?reason }
}
ORDER BY ?product
LIMIT 200
"""),

"CQ15": ("Which WDC offers denote the same product, and what is the evidence?", """
SELECT ?product ?offer ?evidence
WHERE {
  ?product a mpkg:Product .
  { ?product sdo:sameAs ?offer } UNION { ?product sdo:isSimilarTo ?offer }
  OPTIONAL { ?product mpkg:matchEvidence ?evidence }
}
ORDER BY ?product
LIMIT 200
"""),

"CQ16": ("Which products have reviews, and how many?", """
SELECT ?product (COUNT(?review) AS ?nReviews)
WHERE {
  ?product a mpkg:Product ;
           sdo:review ?review .
}
GROUP BY ?product
ORDER BY DESC(?nReviews)
LIMIT 200
"""),

# The only query whose answer depends on text, not on triples. If review text
# is not indexed against attribute terms at population, this returns nothing
# and CQ17 is reported unmet.
"CQ17": ("Which attributes are most mentioned in reviews of a product type?", """
SELECT ?type ?propertyName (COUNT(*) AS ?nMentions)
WHERE {
  ?product a mpkg:Product ;
           mpkg:hasProductType ?type ;
           sdo:review ?review ;
           sdo:additionalProperty ?assertion .
  ?assertion sdo:name ?propertyName ;
             sdo:value ?value .
  ?review sdo:reviewBody ?text .
  FILTER (CONTAINS(LCASE(STR(?text)), LCASE(STR(?value))))
}
GROUP BY ?type ?propertyName
ORDER BY DESC(?nMentions)
LIMIT 100
"""),

"CQ18": ("Which products have dimensions, and in what units?", """
SELECT ?product ?dimension ?value ?unit
WHERE {
  ?product a mpkg:Product .
  { ?product sdo:width ?q  . BIND("width"  AS ?dimension) }
  UNION
  { ?product sdo:height ?q . BIND("height" AS ?dimension) }
  UNION
  { ?product sdo:depth ?q  . BIND("depth"  AS ?dimension) }
  UNION
  { ?product sdo:weight ?q . BIND("weight" AS ?dimension) }
  ?q sdo:value ?value .
  OPTIONAL { ?q gr:hasUnitOfMeasurement ?unit }
}
ORDER BY ?product
LIMIT 200
"""),

# Eligibility is entailed by the mpkg:EligibleProduct defined class, so this
# only returns rows if the graph was materialised by the reasoner.
"CQ19": ("Which products are eligible for demonstration content generation?", """
SELECT ?type (COUNT(DISTINCT ?product) AS ?nEligible)
WHERE {
  ?product a mpkg:EligibleProduct ;
           mpkg:hasProductType ?type .
}
GROUP BY ?type
ORDER BY DESC(?nEligible)
LIMIT 200
"""),

"CQ20": ("Which product types have fewer than five eligible items?", """
SELECT ?type ?typeLabel (COUNT(DISTINCT ?product) AS ?nEligible)
WHERE {
  ?product a mpkg:EligibleProduct ;
           mpkg:hasProductType ?type .
  OPTIONAL { ?type skos:prefLabel ?typeLabel }
}
GROUP BY ?type ?typeLabel
HAVING (COUNT(DISTINCT ?product) < 5)
ORDER BY ?nEligible
LIMIT 500
"""),
}


def main():
    report = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "n_questions": len(QUERIES),
        "queries": {},
    }

    populated = next((p for p in POPULATED_CANDIDATES if os.path.exists(p)), None)
    graph = Graph()

    if populated:
        graph.parse(populated, format="turtle")
        mode = "EXECUTE"
        report["mode"] = mode
        report["graph_file"] = populated
        report["graph_triples"] = len(graph)
        print(f"EXECUTE mode against {populated} ({len(graph)} triples)")
    else:
        if not os.path.exists(ONTOLOGY_TTL):
            sys.exit(f"Neither a populated graph nor {ONTOLOGY_TTL} found.")
        graph.parse(ONTOLOGY_TTL, format="turtle")
        mode = "SYNTAX"
        report["mode"] = mode
        report["graph_file"] = ONTOLOGY_TTL
        report["graph_triples"] = len(graph)
        print("SYNTAX mode: no populated graph found.")
        print("Queries are compiled and executed against the T-Box only.")
        print("Result counts are NOT competency coverage. Rerun after population.")

    print("=" * 70)

    n_compiled = n_nonempty = 0
    for cq_id, (question, body) in QUERIES.items():
        entry = {"question": question, "sparql": (PREFIXES + body).strip()}
        try:
            prepareQuery(PREFIXES + body)
            entry["compiles"] = True
            n_compiled += 1
        except Exception as exc:
            entry["compiles"] = False
            entry["compile_error"] = f"{type(exc).__name__}: {exc}"
            report["queries"][cq_id] = entry
            print(f"  {cq_id:5s} COMPILE FAILED  {exc}")
            continue

        try:
            rows = list(graph.query(PREFIXES + body))
            entry["n_results"] = len(rows)
            entry["sample"] = [[str(v) for v in r] for r in rows[:3]]
            if mode == "EXECUTE":
                entry["answerable"] = len(rows) > 0
                if rows:
                    n_nonempty += 1
                flag = "ANSWERED" if rows else "UNMET   "
                print(f"  {cq_id:5s} {flag}  {len(rows):6d} rows  {question[:44]}")
            else:
                entry["answerable"] = None
                print(f"  {cq_id:5s} compiles         {question[:52]}")
        except Exception as exc:
            entry["execution_error"] = f"{type(exc).__name__}: {exc}"
            entry["answerable"] = False
            print(f"  {cq_id:5s} EXEC FAILED   {exc}")

        report["queries"][cq_id] = entry

    report["n_compiled"] = n_compiled
    print("\n" + "=" * 70)
    print(f"  compiled: {n_compiled} of {len(QUERIES)}")

    if mode == "EXECUTE":
        report["n_answerable"] = n_nonempty
        report["coverage"] = round(n_nonempty / len(QUERIES), 4)
        unmet = [k for k, v in report["queries"].items()
                 if v.get("answerable") is False]
        report["unmet"] = unmet
        print(f"  answerable: {n_nonempty} of {len(QUERIES)} "
              f"({n_nonempty/len(QUERIES):.1%})")
        if unmet:
            print(f"  UNMET: {', '.join(unmet)}")
            print("  Unmet questions are reported in the manuscript, not removed.")
    else:
        print("  Coverage cannot be computed until the graph is populated.")

    with open("cq_coverage_report.json", "w") as fh:
        json.dump(report, fh, indent=2, default=str)
    print("\n  written: cq_coverage_report.json")


if __name__ == "__main__":
    main()
else:
    main()
