"""
Integrity verification for the reasoning bundle, blank-node safe.

Why this replaces the check in build_03 section 3
-------------------------------------------------
That check tested set membership of each ontology triple in the bundle. rdflib
assigns fresh blank node labels on every parse, so any triple touching a blank
node appears absent even when nothing was removed. Comparing mpkg-ontology.ttl
against a second parse of itself reports 8 false losses: the two
mpkg:EligibleProduct owl:Restriction structures, four triples each.

The corrected check compares two things separately:

  1. Ground triples, those touching no blank node, by exact set membership.
     These carry stable identifiers and must match exactly.

  2. Blank node structures, by canonical signature rather than by label. Each
     restriction is reduced to a label-independent tuple of the named subject
     that references it and its sorted predicate-object pairs. Multisets of
     signatures must match.

This runs against files already on disk. It does not re-run the pipeline.

Usage in Colab:
    exec(open('verify_integrity.py').read())
"""

import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone

from rdflib import BNode, Graph
from rdflib.namespace import OWL

ONTOLOGY_TTL = "mpkg-ontology.ttl"
BUNDLE_OWL = "mpkg-reasoning-bundle.owl"


def bnode_signatures(g):
    """Label-independent signatures for every blank node structure in g.

    Each signature is (referencing named subject, referencing predicate,
    sorted predicate-object pairs of the blank node). Nested blank nodes are
    represented by their own signature, computed recursively.
    """
    def sig(node, depth=0):
        if depth > 8:
            return ("<max-depth>",)
        parts = []
        for p, o in g.predicate_objects(node):
            if isinstance(o, BNode):
                parts.append((str(p), sig(o, depth + 1)))
            else:
                parts.append((str(p), str(o)))
        return tuple(sorted(parts, key=repr))

    out = Counter()
    for s, p, o in g:
        if isinstance(o, BNode) and not isinstance(s, BNode):
            out[(str(s), str(p), sig(o))] += 1
    return out


def ground_triples(g):
    return {t for t in g if not any(isinstance(x, BNode) for x in t)}


print("=" * 70)
print("BUNDLE INTEGRITY VERIFICATION")
print("=" * 70)

for f in (ONTOLOGY_TTL, BUNDLE_OWL):
    if not os.path.exists(f):
        sys.exit(f"{f} not found in {os.getcwd()}")

onto = Graph()
onto.parse(ONTOLOGY_TTL, format="turtle")
bundle = Graph()
bundle.parse(BUNDLE_OWL, format="xml")

print(f"\n  ontology : {len(onto)} triples ({ONTOLOGY_TTL})")
print(f"  bundle   : {len(bundle)} triples ({BUNDLE_OWL})")

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "ontology_triples": len(onto),
    "bundle_triples": len(bundle),
}

# --- 1. Ground triples -----------------------------------------------------
# owl:imports is stripped from the bundle by design and is excluded.
onto_ground = {t for t in ground_triples(onto) if t[1] != OWL.imports}
bundle_ground = ground_triples(bundle)
missing_ground = onto_ground - bundle_ground

report["ground_triples_checked"] = len(onto_ground)
report["ground_triples_missing"] = len(missing_ground)
report["missing_ground_examples"] = [
    [str(x) for x in t] for t in list(missing_ground)[:10]
]

print("\n  1. Ground triples")
print(f"     checked : {len(onto_ground)}")
print(f"     missing : {len(missing_ground)}")
for t in list(missing_ground)[:10]:
    print(f"       {t}")

# --- 2. Blank node structures ---------------------------------------------
onto_sigs = bnode_signatures(onto)
bundle_sigs = bnode_signatures(bundle)
missing_sigs = onto_sigs - bundle_sigs

report["bnode_structures_in_ontology"] = sum(onto_sigs.values())
report["bnode_structures_missing"] = sum(missing_sigs.values())

print("\n  2. Blank node structures (label-independent)")
print(f"     in ontology : {sum(onto_sigs.values())}")
print(f"     missing     : {sum(missing_sigs.values())}")
for s, n in list(missing_sigs.items())[:5]:
    print(f"       {n}x  {s[0]} {s[1]}")
    for pred, obj in s[2]:
        print(f"            {pred} -> {obj}")

# --- 3. Demonstrate the old check was the problem --------------------------
reparse = Graph()
reparse.parse(ONTOLOGY_TTL, format="turtle")
naive_self = [t for t in reparse if t not in onto and t[1] != OWL.imports]
report["naive_check_false_positives_against_self"] = len(naive_self)

print("\n  3. Control: the previous naive check, run on the file vs itself")
print(f"     reports {len(naive_self)} 'losses' where the true answer is 0")
print("     This is the artifact that produced mpkg_triples_lost_to_pruning: 8")

# --- Verdict ---------------------------------------------------------------
ok = not missing_ground and not sum(missing_sigs.values())
report["verdict"] = "INTACT" if ok else "DAMAGED"

print("\n" + "=" * 70)
if ok:
    print("  VERDICT: ontology intact in the bundle.")
    print("  Only imported vocabulary axioms were pruned.")
else:
    print("  VERDICT: ontology content is genuinely missing. Investigate")
    print("  before proceeding to population.")
print("=" * 70)

with open("integrity_report.json", "w") as fh:
    json.dump(report, fh, indent=2, default=str)
print("\n  written: integrity_report.json")
