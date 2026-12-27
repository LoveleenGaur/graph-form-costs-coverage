"""
Phase 5c (corrected): scoring harness.

Two defects in build_11_score.py, both found by reading its own output.

1. RECOVERED-ATTRIBUTE SUBSET WAS WRONG (42 instead of 15).
   It counted any normalised material whose label differed from the asserted
   string, so "100% Cotton" normalising to "cotton" was scored as recovered by
   reasoning. That is a normalisation artifact. H4's recovery population is
   products with a fabric type and NO asserted material, which is 15. RQ3 must
   be computed on those 15, not on 42.

2. THE UNSUPPORTED-CLAIM METRIC WAS MISNAMED AND MISLEADING.
   It reported 60-70% across all conditions. The models SEE THE IMAGE. If a
   model says "silver" where metadata says "gray", or names a visible pattern
   the record omits, that is an observation, not a hallucination. The metric
   measures agreement with the metadata record, not truthfulness.

   It is therefore renamed metadata_unsupported_rate, and a second, stricter
   metric is added:

     contradiction_rate   counted ONLY over attribute types the product
                          actually declares. If the record says colour=black
                          and the text says blue, that is a contradiction.
                          If the record declares no colour at all, a colour
                          mention is not counted either way.

   The first is a coverage-style measure of metadata fidelity; the second is
   the closest this design can get to hallucination without human judgment.
   Both are reported. Neither is called a hallucination rate.

Everything else is unchanged: two matching strategies, same compliance rules.

Inputs : <DRIVE>/generations/*.jsonl, sample_400.json, mpkg-kg.ttl
Outputs: scores.csv, scoring_report.json
"""

import csv

# C3 prompts are valid only from build_10c onward. build_10 and build_10b
# dropped attributes that C2 supplied (amendment 005), so their C3 rows
# are excluded from analysis.
# C3 prompts are valid from build_10c; C4 exists only from build_10d.
VALID_C3 = {"build_10c", "build_10d"}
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

COLOUR_SYNONYMS = {
    "grey": "gray", "gray": "gray", "negro": "black", "noir": "black",
    "schwarz": "black", "nero": "black", "preto": "black", "zwart": "black",
    "blanco": "white", "branco": "white", "blau": "blue", "azul": "blue",
    "braun": "brown", "marron": "brown", "cinza": "gray", "verde": "green",
    "amarillo": "yellow", "amarelo": "yellow", "dourado": "gold",
    "silber": "silver", "prata": "silver",
}

NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def norm_text(s):
    return re.sub(r"[^a-z0-9%. ]+", " ", str(s).lower())


def tokens(s):
    return set(re.findall(r"[a-z0-9]+", str(s).lower()))


def fold(w):
    if len(w) > 3 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("es") and not w.endswith("ses"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def match_value(value, text, lenient):
    v = str(value).strip()
    if not v:
        return False
    t = norm_text(text)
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


def compliant(text):
    t = text.strip().lower()
    if len(t) < 20:
        return 0
    if any(t.startswith(p) or p in t[:80] for p in REFUSALS):
        return 0
    words = re.findall(r"[a-z]+", t)
    if len(words) < 5:
        return 0
    if len(set(words)) / len(words) < 0.25:
        return 0
    return 1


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


truth = {}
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
    truth[iid] = attrs

# --- FIX 1: recovery subset defined exactly as H4 defines it ---------------
products = set(g.subjects(RDF.type, MPKG.Product))
has_fabric = {s for s in g.subjects(MPKG.hasFabricType, None) if s in products}
has_asserted_mat = {s for s in g.subjects(SDO.material, None) if s in products}
recovered_attrs = {}
for s in (has_fabric - has_asserted_mat):
    iid = str(s).rsplit("/", 1)[-1]
    vals = {label(o) for o in g.objects(s, MPKG.hasNormalizedMaterial)}
    if vals:
        recovered_attrs[iid] = vals

sizes = sorted(len(v) for v in truth.values())
print(f"  products              : {len(truth)}")
print(f"  attributes per product: median {sizes[len(sizes)//2]}")
print(f"  H4 recovery population: {len(recovered_attrs)} "
      f"(build_11 reported 42; that counted normalisation artifacts)")


# ---------------------------------------------------------------------------
section("2. CLAIM LEXICON")

lexicon = defaultdict(set)
for iid, attrs in truth.items():
    for k, v in attrs.items():
        if not NUM_RE.fullmatch(str(v).strip()):
            lexicon[k].add(str(v).strip().lower())
for c in g.subjects(RDF.type, MPKG.NormalizedColor):
    lexicon["colour"].add(label(c).lower())
for m in g.subjects(RDF.type, MPKG.NormalizedMaterial):
    lexicon["material"].add(label(m).lower())

lex_total = sum(len(v) for v in lexicon.values())
print(f"  {lex_total} values across {len(lexicon)} attributes")


# ---------------------------------------------------------------------------
section("3. LOAD GENERATIONS")

if not os.path.isdir(OUT_DIR):
    sys.exit(f"{OUT_DIR} not found.")
rows, errors = [], 0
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
        elif "output" in r:
            rows.append(r)
print(f"  {len(rows)} usable, {errors} errored")

stale_c3 = sum(1 for r in rows if r.get("condition") == "C3_kg_grounded"
               and r.get("prompt_build") not in VALID_C3)
if stale_c3:
    print(f"  WARNING: {stale_c3} C3 rows predate build_10b and were produced")
    print("  with the flawed prompt. They are scored but flagged; do NOT")
    print("  include them in the analysis.")


# ---------------------------------------------------------------------------
section("4. SCORE")

scored = []
for r in rows:
    iid = r["item_id"]
    text = r.get("output", "")
    attrs = truth.get(iid, {})
    row = {
        "model": r["model"], "condition": r["condition"], "item_id": iid,
        "prompt_build": r.get("prompt_build", "build_10"),
        "output_chars": len(text),
        "output_words": len(re.findall(r"\S+", text)),
        "prompt_chars": r.get("prompt_chars", ""),
        "task_compliance": compliant(text),
        "n_truth_attributes": len(attrs),
        "n_recovered_available": len(recovered_attrs.get(iid, set())),
    }

    for strategy, lenient in (("strict", False), ("lenient", True)):
        hit = sum(1 for v in attrs.values() if match_value(v, text, lenient))
        row[f"coverage_{strategy}"] = round(hit / len(attrs), 4) if attrs else ""
        row[f"n_covered_{strategy}"] = hit

        # Metric A: mentions not backed by the metadata record. NOT a
        # hallucination rate; the model can see the image.
        mentioned = unsupported = 0
        # Metric B: contradictions, counted only where the record declares
        # that attribute type, so a contradiction is genuinely a contradiction.
        declared_mentions = contradictions = 0

        for attr_name, values in lexicon.items():
            true_v = str(attrs.get(attr_name, "")).strip().lower()
            for v in values:
                if not match_value(v, text, lenient):
                    continue
                mentioned += 1
                supported = bool(true_v) and match_value(v, true_v, lenient)
                if not supported:
                    unsupported += 1
                if true_v:
                    declared_mentions += 1
                    if not supported:
                        contradictions += 1

        row[f"n_mentioned_{strategy}"] = mentioned
        row[f"metadata_unsupported_rate_{strategy}"] = (
            round(unsupported / mentioned, 4) if mentioned else "")
        row[f"n_declared_mentions_{strategy}"] = declared_mentions
        row[f"contradiction_rate_{strategy}"] = (
            round(contradictions / declared_mentions, 4)
            if declared_mentions else "")

        rec = recovered_attrs.get(iid, set())
        row[f"n_recovered_used_{strategy}"] = sum(
            1 for v in rec if match_value(v, text, lenient))

    scored.append(row)

with open("scores.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(scored[0].keys()))
    w.writeheader()
    w.writerows(scored)
print(f"  wrote scores.csv: {len(scored)} rows")


# ---------------------------------------------------------------------------
section("5. DESCRIPTIVE SUMMARY")

groups = defaultdict(list)
for s in scored:
    groups[(s["model"], s["condition"], s["prompt_build"])].append(s)


def mean(vals):
    vals = [v for v in vals if v != ""]
    return round(sum(vals) / len(vals), 4) if vals else None


print(f"\n  {'model':13s} {'condition':16s} {'build':10s} {'n':>4s} "
      f"{'cov':>6s} {'meta_uns':>9s} {'contra':>7s} {'compl':>6s} {'words':>6s}")
summary = {}
for k in sorted(groups):
    v = groups[k]
    d = {
        "n": len(v),
        "coverage_strict": mean([x["coverage_strict"] for x in v]),
        "coverage_lenient": mean([x["coverage_lenient"] for x in v]),
        "metadata_unsupported_rate_strict":
            mean([x["metadata_unsupported_rate_strict"] for x in v]),
        "contradiction_rate_strict":
            mean([x["contradiction_rate_strict"] for x in v]),
        "contradiction_rate_lenient":
            mean([x["contradiction_rate_lenient"] for x in v]),
        "task_compliance": mean([x["task_compliance"] for x in v]),
        "output_words": mean([x["output_words"] for x in v]),
    }
    summary[f"{k[0]}|{k[1]}|{k[2]}"] = d
    print(f"  {k[0]:13s} {k[1]:16s} {k[2]:10s} {d['n']:4d} "
          f"{str(d['coverage_strict']):>6s} "
          f"{str(d['metadata_unsupported_rate_strict']):>9s} "
          f"{str(d['contradiction_rate_strict']):>7s} "
          f"{str(d['task_compliance']):>6s} {str(d['output_words']):>6s}")

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "n_scored": len(scored),
    "n_errored_generations": errors,
    "stale_c3_rows": stale_c3,
    "lexicon_size": lex_total,
    "lexicon_by_attribute": {k: len(v) for k, v in lexicon.items()},
    "h4_recovery_population": len(recovered_attrs),
    "metric_definitions": {
        "coverage": "proportion of the product's metadata attributes appearing "
                    "in the generated text",
        "metadata_unsupported_rate": "proportion of lexicon values mentioned in "
                                     "the text that the metadata record does "
                                     "not support. NOT a hallucination rate: "
                                     "the model sees the image and may "
                                     "correctly describe attributes the record "
                                     "omits.",
        "contradiction_rate": "proportion of mentions, counted only over "
                              "attribute types the record DECLARES, that "
                              "disagree with the declared value. The closest "
                              "this design gets to hallucination without human "
                              "judgment.",
    },
    "summary": summary,
    "note": "Descriptive only. Inference is in build_12_analyse.py.",
}
with open("scoring_report.json", "w") as fh:
    json.dump(report, fh, indent=2, default=str)
print("\n  written: scoring_report.json")
