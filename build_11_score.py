"""
Phase 5c: Scoring harness (Protocol v1.3 section 8).

CPU only. Scores whatever generations exist, so it can be validated now
against the C1 and C2 rows already produced.

Metrics
-------
  attribute_coverage      proportion of a product's ground-truth attributes
                          that appear in the generated text
  unsupported_claim_rate  proportion of attribute values MENTIONED in the text
                          that are not true of this product
  task_compliance         binary: is this a product description at all
  output_words/chars      length, for the length-control analysis

Every coverage and factuality metric is computed under TWO matching
strategies, as the protocol requires after the lexical-matching criticism of
the prior study:

  strict   case-insensitive whole-token match on the literal value
  lenient  additionally: punctuation stripped, simple plural folding,
           colour translations applied, numeric values matched with 2%
           tolerance and unit-insensitively

A conclusion that holds under only one strategy is reported as unstable.

On the unsupported-claim lexicon
--------------------------------
Reviewers criticised the prior study's small lexicon. Here the lexicon is
built from EVERY attribute value observed across the whole 400-product sample,
plus the canonical colour and material vocabularies, and its size is reported.
A value counts as an unsupported claim only when it appears in the text, is in
the lexicon, and is NOT true of the product being described.

Inputs : <DRIVE>/generations/*.jsonl, sample_400.json, mpkg-kg.ttl
Outputs: scores.csv, scoring_report.json
"""

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

DRIVE = "/content/drive/MyDrive/mpkg-paper"
OUT_DIR = os.path.join(DRIVE, "generations")

REFUSALS = ("i cannot", "i can't", "i am unable", "i'm unable", "as an ai",
            "sorry, i", "i do not have", "i don't have")

# Colour translations, mirroring build_08b, for lenient matching.
COLOUR_SYNONYMS = {
    "grey": "gray", "gray": "gray", "negro": "black", "noir": "black",
    "schwarz": "black", "nero": "black", "preto": "black", "zwart": "black",
    "blanco": "white", "branco": "white", "blau": "blue", "azul": "blue",
    "braun": "brown", "marron": "brown", "cinza": "gray", "verde": "green",
    "amarillo": "yellow", "amarelo": "yellow", "dourado": "gold",
    "silber": "silver", "prata": "silver",
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def norm_text(s):
    return re.sub(r"[^a-z0-9%. ]+", " ", str(s).lower())


def tokens(s):
    return set(re.findall(r"[a-z0-9]+", str(s).lower()))


def fold(w):
    """Crude plural folding, deliberately conservative."""
    if len(w) > 3 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("es") and not w.endswith("ses"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


def match_value(value, text, lenient):
    """Is this attribute value present in the text?"""
    v = str(value).strip()
    if not v:
        return False
    t = norm_text(text)

    # Numeric values: compare numbers, ignore the unit word.
    nums = NUM_RE.findall(v)
    if nums and len(v) < 40:
        target = float(nums[0])
        for m in NUM_RE.findall(t):
            try:
                got = float(m)
            except ValueError:
                continue
            if got == target:
                return True
            if lenient and target and abs(got - target) / abs(target) <= 0.02:
                return True
        if not lenient:
            return False

    vt = {w for w in tokens(v) if len(w) > 2}
    if not vt:
        return False
    tt = tokens(t)
    if vt <= tt:
        return True
    if not lenient:
        return False

    vt2 = {COLOUR_SYNONYMS.get(fold(w), fold(w)) for w in vt}
    tt2 = {COLOUR_SYNONYMS.get(fold(w), fold(w)) for w in tt}
    return vt2 <= tt2


# ---------------------------------------------------------------------------
section("1. GROUND TRUTH")

for f in ("sample_400.json", "mpkg-kg.ttl"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")

with open("sample_400.json") as fh:
    sample = json.load(fh)

from rdflib import Graph, Namespace
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
GR = Namespace("http://purl.org/goodrelations/v1#")
D = Namespace("https://w3id.org/mpkg/data/")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")


def en(field):
    return [it["value"] for it in (field or [])
            if isinstance(it, dict)
            and str(it.get("language_tag", "")).startswith("en_US")
            and it.get("value")]


def label(node):
    for l in g.objects(node, SKOS.prefLabel):
        return str(l)
    for l in g.objects(node, SDO.name):
        return str(l)
    return str(node).rsplit("/", 1)[-1]


truth = {}          # item_id -> {attribute_name: value}
recovered_attrs = {}   # item_id -> set of values present only via reasoning

for iid, rec in sample.items():
    attrs = {}
    b = en(rec.get("brand")) or [x.get("value") for x in (rec.get("brand") or [])
                                 if isinstance(x, dict) and x.get("value")]
    if b:
        attrs["brand"] = b[0]
    for key, name in (("color", "colour"), ("material", "material"),
                      ("style", "style"), ("fabric_type", "fabric"),
                      ("pattern", "pattern"), ("item_shape", "shape"),
                      ("finish_type", "finish")):
        v = en(rec.get(key))
        if v:
            attrs[name] = v[0]
    dims = rec.get("item_dimensions") or {}
    if isinstance(dims, dict):
        for k in ("height", "width", "length"):
            e = dims.get(k)
            if isinstance(e, dict):
                nv = e.get("normalized_value") or {}
                val = nv.get("value", e.get("value"))
                if val is not None:
                    attrs[k] = f"{val}"
    w = rec.get("item_weight")
    if isinstance(w, list) and w and isinstance(w[0], dict):
        nv = w[0].get("normalized_value") or {}
        val = nv.get("value", w[0].get("value"))
        if val is not None:
            attrs["weight"] = f"{val}"

    prod = D[f"product/{iid}"]
    asserted_mat = {str(o).strip().lower() for o in g.objects(prod, SDO.material)}
    rec_vals = set()
    for m in g.objects(prod, MPKG.hasNormalizedMaterial):
        lab = label(m)
        if lab.lower() not in asserted_mat:
            rec_vals.add(lab)
    if rec_vals:
        recovered_attrs[iid] = rec_vals

    truth[iid] = attrs

sizes = sorted(len(v) for v in truth.values())
print(f"  products            : {len(truth)}")
print(f"  attributes per product: median {sizes[len(sizes)//2]}, "
      f"min {sizes[0]}, max {sizes[-1]}")
print(f"  products with a reasoning-recovered attribute: {len(recovered_attrs)}")


# ---------------------------------------------------------------------------
section("2. CLAIM LEXICON")

lexicon = defaultdict(set)     # attribute name -> all values seen anywhere
for iid, attrs in truth.items():
    for k, v in attrs.items():
        if not NUM_RE.fullmatch(str(v).strip()):
            lexicon[k].add(str(v).strip().lower())
for c in g.subjects(RDF.type, MPKG.NormalizedColor):
    lexicon["colour"].add(label(c).lower())
for m in g.subjects(RDF.type, MPKG.NormalizedMaterial):
    lexicon["material"].add(label(m).lower())

lex_total = sum(len(v) for v in lexicon.values())
print(f"  lexicon: {lex_total} distinct values across {len(lexicon)} attributes")
for k in sorted(lexicon, key=lambda x: -len(lexicon[x]))[:8]:
    print(f"    {len(lexicon[k]):5d}  {k}")


# ---------------------------------------------------------------------------
section("3. LOAD GENERATIONS")

if not os.path.isdir(OUT_DIR):
    sys.exit(f"{OUT_DIR} not found.")

rows = []
errors = 0
for fn in sorted(os.listdir(OUT_DIR)):
    if not fn.endswith(".jsonl"):
        continue
    for line in open(os.path.join(OUT_DIR, fn)):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if "error" in r:
            errors += 1
            continue
        if "output" in r:
            rows.append(r)

print(f"  generations: {len(rows)} usable, {errors} errored")
per = Counter((r["model"], r["condition"]) for r in rows)
for k in sorted(per):
    print(f"    {k[0]:14s} {k[1]:16s} {per[k]}")


# ---------------------------------------------------------------------------
section("4. SCORE")


def compliant(text):
    t = text.strip().lower()
    if len(t) < 20:
        return 0
    if any(t.startswith(p) or p in t[:80] for p in REFUSALS):
        return 0
    words = re.findall(r"[a-z]+", t)
    if len(words) < 5:
        return 0
    if len(set(words)) / len(words) < 0.25:     # degenerate repetition
        return 0
    return 1


scored = []
for r in rows:
    iid = r["item_id"]
    text = r.get("output", "")
    attrs = truth.get(iid, {})
    row = {
        "model": r["model"], "condition": r["condition"], "item_id": iid,
        "output_chars": len(text),
        "output_words": len(re.findall(r"\S+", text)),
        "prompt_chars": r.get("prompt_chars", ""),
        "task_compliance": compliant(text),
        "n_truth_attributes": len(attrs),
    }

    for strategy, lenient in (("strict", False), ("lenient", True)):
        hit = sum(1 for v in attrs.values() if match_value(v, text, lenient))
        row[f"coverage_{strategy}"] = round(hit / len(attrs), 4) if attrs else ""
        row[f"n_covered_{strategy}"] = hit

        mentioned = unsupported = 0
        for attr_name, values in lexicon.items():
            true_v = str(attrs.get(attr_name, "")).strip().lower()
            for v in values:
                if match_value(v, text, lenient):
                    mentioned += 1
                    if not true_v or not match_value(v, true_v, lenient):
                        unsupported += 1
        row[f"n_mentioned_{strategy}"] = mentioned
        row[f"n_unsupported_{strategy}"] = unsupported
        row[f"unsupported_rate_{strategy}"] = (
            round(unsupported / mentioned, 4) if mentioned else "")

        rec = recovered_attrs.get(iid, set())
        row[f"n_recovered_used_{strategy}"] = sum(
            1 for v in rec if match_value(v, text, lenient))
    row["n_recovered_available"] = len(recovered_attrs.get(iid, set()))
    scored.append(row)

fields = list(scored[0].keys()) if scored else []
with open("scores.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=fields)
    w.writeheader()
    w.writerows(scored)
print(f"  wrote scores.csv: {len(scored)} rows")


# ---------------------------------------------------------------------------
section("5. DESCRIPTIVE SUMMARY (no inference here)")

summary = defaultdict(dict)
groups = defaultdict(list)
for s in scored:
    groups[(s["model"], s["condition"])].append(s)


def mean(vals):
    vals = [v for v in vals if v != ""]
    return round(sum(vals) / len(vals), 4) if vals else None


print(f"\n  {'model':14s} {'condition':16s} {'n':>4s} {'cov_str':>8s} "
      f"{'cov_len':>8s} {'unsup_str':>10s} {'compl':>6s} {'words':>6s}")
for k in sorted(groups):
    v = groups[k]
    d = {
        "n": len(v),
        "coverage_strict": mean([x["coverage_strict"] for x in v]),
        "coverage_lenient": mean([x["coverage_lenient"] for x in v]),
        "unsupported_rate_strict": mean([x["unsupported_rate_strict"] for x in v]),
        "unsupported_rate_lenient": mean([x["unsupported_rate_lenient"] for x in v]),
        "task_compliance": mean([x["task_compliance"] for x in v]),
        "output_words": mean([x["output_words"] for x in v]),
    }
    summary[f"{k[0]}|{k[1]}"] = d
    print(f"  {k[0]:14s} {k[1]:16s} {d['n']:4d} "
          f"{str(d['coverage_strict']):>8s} {str(d['coverage_lenient']):>8s} "
          f"{str(d['unsupported_rate_strict']):>10s} "
          f"{str(d['task_compliance']):>6s} {str(d['output_words']):>6s}")

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "n_scored": len(scored),
    "n_errored_generations": errors,
    "lexicon_size": lex_total,
    "lexicon_by_attribute": {k: len(v) for k, v in lexicon.items()},
    "truth_attributes_median": sizes[len(sizes)//2],
    "products_with_recovered_attribute": len(recovered_attrs),
    "matching_strategies": {
        "strict": "case-insensitive whole-token match on the literal value",
        "lenient": "strict, plus punctuation stripping, plural folding, "
                   "colour translation, and 2% numeric tolerance",
    },
    "summary": dict(summary),
    "note": ("Descriptive only. Paired tests, effect sizes and multiplicity "
             "correction are computed in build_12_analyse.py."),
}
with open("scoring_report.json", "w") as fh:
    json.dump(report, fh, indent=2, default=str)
print("\n  written: scoring_report.json")

if any(k.endswith("C3_kg_grounded") for k in summary):
    print("\n  C3 rows present. If they predate build_10b they were produced")
    print("  with the flawed prompt and must not be analysed.")
else:
    print("\n  No C3 rows yet. Coverage of C1 vs C2 already shows whether")
    print("  grounding works; the C2 vs C3 contrast awaits the rerun.")
