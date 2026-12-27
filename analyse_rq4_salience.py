"""
RQ4: item-level attribute salience (exploratory).

The question
------------
Do the attributes buyers mention in reviews of a product appear more often in
grounded output than in ungrounded output, and does structured grounding
surface them more than flat grounding?

Design history. RQ4 began as a user-profile study and was replaced by this
item-level analysis before any generation run, because only 20 users reviewed
three or more sampled products against a threshold of 30 (amendment 004). The
item-level version needs reviews per product rather than per user, and 306 of
400 products carry at least one review.

Method
------
For each product with reviews, the attributes the record declares are matched
against the review text. An attribute is "buyer-salient" for that product if a
reviewer mentions its value. The analysis then asks what proportion of
buyer-salient attributes each condition's generated text covers.

This is a proxy and the protocol says so. Reviews are written after purchase.
What a reviewer mentions is not necessarily what a prospective buyer wanted
surfaced beforehand. The construct-validity limitation in Protocol section 10
applies with full force and is restated in the output.

Reported descriptively with paired tests where the subgroup is large enough.

CPU only. Requires scores.csv, sample_400.json, mpkg-kg.ttl, and the
generations on Drive.

Output: rq4_salience_report.json
"""

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

import numpy as np
from scipy import stats

DRIVE = "/content/drive/MyDrive/mpkg-paper"
OUT_DIR = os.path.join(DRIVE, "generations")
VALID_C3 = {"build_10c"}
MIN_PAIRS = 20

NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")
COLOUR_SYNONYMS = {"grey": "gray", "gray": "gray"}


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


def mentions(value, text):
    """Lenient matching, as used for the salience judgement."""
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
            if got == target or (target and abs(got - target) / abs(target) <= 0.02):
                return True
    vt = {w for w in tokens(v) if len(w) > 2}
    if not vt:
        return False
    tt = tokens(t)
    if vt <= tt:
        return True
    return ({COLOUR_SYNONYMS.get(fold(w), fold(w)) for w in vt}
            <= {COLOUR_SYNONYMS.get(fold(w), fold(w)) for w in tt})


# ---------------------------------------------------------------------------
section("1. INPUTS")

for f in ("sample_400.json", "mpkg-kg.ttl"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")
if not os.path.isdir(OUT_DIR):
    sys.exit(f"{OUT_DIR} not found.")

sample = json.load(open("sample_400.json"))

from rdflib import Graph, Namespace
from rdflib.namespace import RDF

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
D = Namespace("https://w3id.org/mpkg/data/")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")


def en(f_):
    return [it["value"] for it in (f_ or [])
            if isinstance(it, dict)
            and str(it.get("language_tag", "")).startswith("en_US")
            and it.get("value")]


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
    truth[iid] = attrs

reviews = defaultdict(list)
for prod, rev in g.subject_objects(SDO.review):
    iid = str(prod).rsplit("/", 1)[-1]
    for body in g.objects(rev, SDO.reviewBody):
        reviews[iid].append(str(body))
print(f"  products with reviews: {len(reviews)}")


# ---------------------------------------------------------------------------
section("2. BUYER-SALIENT ATTRIBUTES")

salient = {}
for iid, revs in reviews.items():
    attrs = truth.get(iid, {})
    if not attrs:
        continue
    text = " ".join(revs)
    hits = {k: v for k, v in attrs.items() if mentions(v, text)}
    if hits:
        salient[iid] = hits

counts = sorted(len(v) for v in salient.values())
print(f"  products with >=1 buyer-salient attribute: {len(salient)}")
if counts:
    print(f"  salient attributes per product: median {counts[len(counts)//2]}, "
          f"max {counts[-1]}")
kinds = Counter(k for v in salient.values() for k in v)
print("  which attributes buyers mention:")
for k, n in kinds.most_common():
    print(f"    {n:5d}  {k}")

if len(salient) < MIN_PAIRS:
    print(f"\n  Only {len(salient)} products qualify, below the {MIN_PAIRS} "
          f"needed.")
    print("  RQ4 is reported as not analysable on this sample.")
    json.dump({"generated_utc": datetime.now(timezone.utc).isoformat(),
               "products_with_reviews": len(reviews),
               "products_with_salient_attributes": len(salient),
               "verdict": "NOT ANALYSABLE"},
              open("rq4_salience_report.json", "w"), indent=2)
    sys.exit(0)


# ---------------------------------------------------------------------------
section("3. SALIENT-ATTRIBUTE COVERAGE BY CONDITION")

gens = defaultdict(dict)
for fn in os.listdir(OUT_DIR):
    if not fn.endswith(".jsonl"):
        continue
    for line in open(os.path.join(OUT_DIR, fn)):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if "output" not in r:
            continue
        if (r["condition"] == "C3_kg_grounded"
                and r.get("prompt_build") not in VALID_C3):
            continue
        gens[(r["model"], r["condition"])][r["item_id"]] = r["output"]

scores = defaultdict(dict)
for (model, cond), items in gens.items():
    for iid, text in items.items():
        if iid not in salient:
            continue
        s = salient[iid]
        hit = sum(1 for v in s.values() if mentions(v, text))
        scores[(model, cond)][iid] = hit / len(s)

print(f"\n  {'model':14s} {'condition':16s} {'n':>4s} {'salient cov':>12s}")
summary = {}
for k in sorted(scores):
    v = list(scores[k].values())
    summary[f"{k[0]}|{k[1]}"] = {"n": len(v), "mean": round(float(np.mean(v)), 4)}
    print(f"  {k[0]:14s} {k[1]:16s} {len(v):4d} {np.mean(v):12.4f}")


# ---------------------------------------------------------------------------
section("4. PAIRED CONTRASTS")

CONTRASTS = [("C2_flat", "C1_prompt_only"),
             ("C3_kg_grounded", "C1_prompt_only"),
             ("C3_kg_grounded", "C2_flat")]
results = {}
print(f"\n  {'contrast':46s} {'n':>4s} {'diff':>8s} {'d':>7s} {'p':>9s}")
for model in sorted({k[0] for k in scores}):
    for a, b in CONTRASTS:
        ca, cb = scores.get((model, a), {}), scores.get((model, b), {})
        common = sorted(set(ca) & set(cb))
        if len(common) < MIN_PAIRS:
            continue
        xa = np.array([ca[i] for i in common], float)
        xb = np.array([cb[i] for i in common], float)
        diff = xa - xb
        if np.allclose(diff, 0):
            continue
        sw = float(stats.shapiro(diff)[1])
        test, p = (("paired t", float(stats.ttest_rel(xa, xb)[1])) if sw > 0.05
                   else ("wilcoxon", float(stats.wilcoxon(xa, xb)[1])))
        d = float(np.mean(diff) / np.std(diff, ddof=1))
        key = f"{model}|{a}_vs_{b}"
        results[key] = {"n": len(common), "mean_diff": float(np.mean(diff)),
                        "d": d, "test": test, "p": p,
                        "p_bonferroni": min(1.0, p * len(CONTRASTS))}
        print(f"  {key[:46]:46s} {len(common):4d} {np.mean(diff):8.4f} "
              f"{d:7.3f} {min(1.0, p*len(CONTRASTS)):9.2e}")


# ---------------------------------------------------------------------------
section("5. REPORT")

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "products_with_reviews": len(reviews),
    "products_with_salient_attributes": len(salient),
    "salient_attribute_kinds": dict(kinds.most_common()),
    "condition_means": summary,
    "contrasts": results,
    "limitation": (
        "Reviews are written after purchase. What a reviewer mentions is not "
        "necessarily what a prospective buyer wanted surfaced beforehand. This "
        "is an offline proxy for adaptation relevance, not a measure of it."
    ),
    "verdict": "ANALYSED",
}
json.dump(report, open("rq4_salience_report.json", "w"), indent=2, default=str)
print("  written: rq4_salience_report.json")
print("\n  Reviews are post-purchase. This measures agreement with what buyers")
print("  happened to mention, not what a buyer would have wanted to see.")
