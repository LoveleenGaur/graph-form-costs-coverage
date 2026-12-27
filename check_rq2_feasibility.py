"""
RQ2 feasibility check, before building anything.

The question
------------
RQ2 claims ontology-mediated entity resolution beats string-similarity and
embedding baselines on WDC Products. The mechanism is (a) normalisation through
the SKOS colour and material concepts built from ABO, and (b) typed attribute
comparison, brand against brand rather than bag-of-words.

Both need the WDC offers to actually contain the things we normalise. If they
do not, the mechanism has no leverage and RQ2 fails for reasons that have
nothing to do with implementation quality.

There is a concrete reason to doubt it. WDC's 2020 benchmark covers computers,
cameras, watches and shoes. Our sample is dominated by grocery, home and
furniture, with 6 footwear products. The vocabulary may not transfer at all.

Criteria, fixed before running
------------------------------
The mechanism is viable only if BOTH hold on the gold pairs:

  1. At least 30% of pairs have a brand on BOTH sides. Below that, typed
     brand comparison applies to too few pairs to move F1.
  2. At least 20% of offers contain at least one term from our normalised
     colour or material vocabulary. Below that, normalisation is inert.

If either fails, RQ2 is dropped from the paper by amendment rather than built
and reported as a null from a mechanism we never confirmed was applicable.

Downloads only the small WDC sample files, not the full benchmark.

Requires mpkg-kg.ttl. Output: rq2_feasibility.json
"""

import io
import json
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone

import requests
from rdflib import Graph, Namespace
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")

BASE = ("https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/"
        "data/")

# Confirmed reachable in probe_01. Small files only.
CANDIDATES = [
    ("wdc2022_pairwise_sample", BASE + "wdc-products/sample_pairwise.json"),
    ("wdc2022_corpus_sample",   BASE + "wdc-products/sample_corpus.json"),
    ("wdc2020_shoes_sample",    BASE + "v2/samples/shoes_train_xlarge_sample.json"),
    ("wdc2020_computers_sample", BASE + "v2/samples/computers_train_xlarge_sample.json"),
]

MIN_BRAND_PAIR_RATE = 0.30
MIN_VOCAB_OFFER_RATE = 0.20

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "criteria": {
        "min_brand_both_sides_rate": MIN_BRAND_PAIR_RATE,
        "min_vocab_offer_rate": MIN_VOCAB_OFFER_RATE,
    },
    "sources": {},
    "vocabulary": {},
    "measurements": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


# ---------------------------------------------------------------------------
# 1. Our vocabulary, taken from the graph we actually built
# ---------------------------------------------------------------------------
section("1. OUR NORMALISED VOCABULARY")

if not os.path.exists("mpkg-kg.ttl"):
    sys.exit("mpkg-kg.ttl not found.")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")


def labels_of(cls):
    out = set()
    for c in g.subjects(RDF.type, cls):
        for l in g.objects(c, SKOS.prefLabel):
            t = str(l).strip().lower()
            if len(t) >= 3:
                out.add(t)
    return out


colours = labels_of(MPKG.NormalizedColor)
materials = labels_of(MPKG.NormalizedMaterial)
brands = {str(o).strip().lower()
          for b in g.subjects(RDF.type, SDO.Brand)
          for o in g.objects(b, SDO.name) if len(str(o).strip()) >= 3}
ptypes = {str(l).strip().lower()
          for t in g.subjects(RDF.type, MPKG.ProductType)
          for l in g.objects(t, SKOS.prefLabel)}

REPORT["vocabulary"] = {
    "normalised_colours": len(colours),
    "normalised_materials": len(materials),
    "brands": len(brands),
    "product_types": len(ptypes),
    "colour_examples": sorted(colours)[:15],
    "material_examples": sorted(materials)[:15],
}
print(f"  normalised colours : {len(colours)}  e.g. {sorted(colours)[:6]}")
print(f"  normalised materials: {len(materials)}  e.g. {sorted(materials)[:6]}")
print(f"  brands              : {len(brands)}")
print(f"  product types       : {len(ptypes)}")

vocab = colours | materials
vocab_re = re.compile(r"\b(" + "|".join(re.escape(v) for v in sorted(vocab)) + r")\b",
                      re.I) if vocab else None


# ---------------------------------------------------------------------------
# 2. Fetch WDC samples
# ---------------------------------------------------------------------------
section("2. FETCH WDC SAMPLES")

datasets = {}
for name, url in CANDIDATES:
    entry = {"url": url}
    try:
        r = requests.get(url, timeout=180)
        entry["status"] = r.status_code
        if r.status_code >= 400:
            print(f"  {name}: HTTP {r.status_code}")
            REPORT["sources"][name] = entry
            continue
        entry["bytes"] = len(r.content)
        # These files are JSON Lines in some releases, a JSON array in others.
        text = r.content.decode("utf-8", "replace")
        recs = []
        try:
            obj = json.loads(text)
            recs = obj if isinstance(obj, list) else [obj]
            entry["format"] = "json"
        except json.JSONDecodeError:
            for line in text.splitlines():
                line = line.strip()
                if line:
                    try:
                        recs.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
            entry["format"] = "jsonl"
        entry["n_records"] = len(recs)
        datasets[name] = recs
        print(f"  {name}: {len(recs)} records, {len(r.content)/1024:.0f} KB, "
              f"{entry['format']}")
    except Exception as exc:
        entry["error"] = f"{type(exc).__name__}: {exc}"
        print(f"  {name}: ERROR {exc}")
    REPORT["sources"][name] = entry

if not datasets:
    sys.exit("No WDC sample resolved. Cannot assess RQ2 feasibility.")


# ---------------------------------------------------------------------------
# 3. Structure, discovered not assumed
# ---------------------------------------------------------------------------
section("3. RECORD STRUCTURE")

for name, recs in datasets.items():
    keys = Counter()
    for r in recs[:5000]:
        if isinstance(r, dict):
            for k in r:
                keys[k] += 1
    n = min(len(recs), 5000)
    REPORT["sources"][name]["field_fill"] = {
        k: round(c / n, 4) for k, c in keys.most_common(30)
    }
    print(f"\n  {name} ({n} inspected)")
    for k, c in keys.most_common(20):
        print(f"    {c/n:6.1%}  {k}")
    if recs:
        ex = json.dumps(recs[0], ensure_ascii=False)[:400]
        REPORT["sources"][name]["example"] = ex
        print(f"    e.g. {ex[:240]}")


# ---------------------------------------------------------------------------
# 4. Measurements against the two criteria
# ---------------------------------------------------------------------------
section("4. MEASUREMENTS")


def text_of(rec, side=""):
    """Concatenate the textual fields on one side of a record."""
    parts = []
    for k, v in rec.items():
        if side and not k.endswith(side):
            continue
        if isinstance(v, str):
            parts.append(v)
    return " ".join(parts)


def brand_fields(rec):
    return [k for k in rec if "brand" in k.lower()]


for name, recs in datasets.items():
    m = {}
    sample = recs[:20000]
    n = len(sample)
    if not n:
        continue

    bfields = Counter()
    for r in sample:
        if isinstance(r, dict):
            for k in brand_fields(r):
                if r.get(k) not in (None, "", "null"):
                    bfields[k] += 1
    m["brand_field_fill"] = {k: round(c / n, 4) for k, c in bfields.most_common()}

    # Criterion 1: pairs with brand on BOTH sides.
    left = [k for k in bfields if k.endswith("_left")]
    right = [k for k in bfields if k.endswith("_right")]
    if left and right:
        both = sum(
            1 for r in sample
            if any(r.get(k) not in (None, "", "null") for k in left)
            and any(r.get(k) not in (None, "", "null") for k in right)
        )
        m["pairs_with_brand_both_sides"] = both
        m["brand_both_sides_rate"] = round(both / n, 4)
    else:
        m["brand_both_sides_rate"] = None
        m["note_brand"] = ("no *_left / *_right brand fields; this file is a "
                           "corpus, not a pair file")

    # Criterion 2: offers containing at least one vocabulary term.
    if vocab_re:
        hits = 0
        hit_terms = Counter()
        for r in sample:
            if not isinstance(r, dict):
                continue
            found = vocab_re.findall(text_of(r))
            if found:
                hits += 1
                for f in found[:5]:
                    hit_terms[f.lower()] += 1
        m["offers_with_vocab_term"] = hits
        m["vocab_offer_rate"] = round(hits / n, 4)
        m["top_matching_terms"] = dict(hit_terms.most_common(15))

    REPORT["measurements"][name] = m
    print(f"\n  {name} (n={n})")
    if m.get("brand_both_sides_rate") is not None:
        print(f"    brand on both sides : {m['brand_both_sides_rate']:.1%} "
              f"(need {MIN_BRAND_PAIR_RATE:.0%})")
    else:
        print(f"    brand pairs         : {m.get('note_brand')}")
    if "vocab_offer_rate" in m:
        print(f"    offers with our vocab: {m['vocab_offer_rate']:.1%} "
              f"(need {MIN_VOCAB_OFFER_RATE:.0%})")
        print(f"    top terms hit       : "
              f"{list(m['top_matching_terms'])[:8]}")


# ---------------------------------------------------------------------------
# 5. Verdict
# ---------------------------------------------------------------------------
section("5. VERDICT")

brand_rates = [m["brand_both_sides_rate"] for m in REPORT["measurements"].values()
               if m.get("brand_both_sides_rate") is not None]
vocab_rates = [m["vocab_offer_rate"] for m in REPORT["measurements"].values()
               if "vocab_offer_rate" in m]

best_brand = max(brand_rates) if brand_rates else None
best_vocab = max(vocab_rates) if vocab_rates else None

crit1 = best_brand is not None and best_brand >= MIN_BRAND_PAIR_RATE
crit2 = best_vocab is not None and best_vocab >= MIN_VOCAB_OFFER_RATE

REPORT["verdict"] = {
    "best_brand_both_sides_rate": best_brand,
    "best_vocab_offer_rate": best_vocab,
    "criterion_1_brand": crit1,
    "criterion_2_vocabulary": crit2,
    "result": "VIABLE" if (crit1 and crit2) else "NOT VIABLE",
}

print(f"  best brand-both-sides rate : "
      f"{best_brand if best_brand is None else f'{best_brand:.1%}'} "
      f"(need {MIN_BRAND_PAIR_RATE:.0%})  -> {'pass' if crit1 else 'FAIL'}")
print(f"  best vocabulary reach      : "
      f"{best_vocab if best_vocab is None else f'{best_vocab:.1%}'} "
      f"(need {MIN_VOCAB_OFFER_RATE:.0%})  -> {'pass' if crit2 else 'FAIL'}")

print()
if crit1 and crit2:
    print("  VIABLE. Build the three matchers and evaluate on the gold splits.")
else:
    print("  NOT VIABLE. The ontology mechanism has too little to grip on.")
    print("  Drop RQ2 by amendment to Protocol v1.3. Do NOT build it and")
    print("  report a null: a null from a mechanism that was never applicable")
    print("  says nothing about ontology-mediated matching.")
    print("  The paper then rests on the ontology, competency coverage, and")
    print("  the structured-versus-flat grounding experiment.")

with open("rq2_feasibility.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, ensure_ascii=False, default=str)
print("\n  written: rq2_feasibility.json")
