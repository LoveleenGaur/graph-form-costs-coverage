"""
Phase 5d: Statistical analysis and results manifest (Protocol v1.4 section 9).

CPU only. Runs on whatever is scored, so it can be validated now against the
C1/C2 rows and rerun unchanged when all 3,600 generations exist.

What it does
------------
  - pairs observations by (model, item_id) across conditions
  - Shapiro-Wilk on each paired-difference distribution, then a paired t-test
    where normality is acceptable and Wilcoxon signed-rank otherwise, with the
    choice recorded per contrast
  - Cohen's d for paired data with 95% bootstrap CIs (10,000 resamples,
    seed 20260829)
  - Bonferroni correction across the three pairwise contrasts within each model
  - the preregistered subset analysis (amendment 005) on products where the
    graph contributes: normalised colour differing from raw, or material
    recovered from fabric type
  - per-group breakdown by Amazon Reviews category (amendment 002)
  - emits results_manifest.json containing EVERY number the manuscript cites,
    each tagged with the input file checksums it came from

Exclusions applied automatically
--------------------------------
Rows tagged prompt_build != build_10b in condition C3 are excluded: they were
produced with the defective C3 prompt (amendment 005). The count excluded is
reported, not hidden.

Inputs : scores.csv, sample_400.json, linked_asins.json, mpkg-kg.ttl
Outputs: results_manifest.json, results_tables.md
"""

import csv

# C3 prompts are valid only from build_10c onward. build_10 and build_10b
# dropped attributes that C2 supplied (amendment 005), so their C3 rows
# are excluded from analysis.
# C3 prompts are valid from build_10c; C4 exists only from build_10d.
VALID_C3 = {"build_10c", "build_10d"}
import hashlib
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np
from scipy import stats

SEED = 20260829
N_BOOT = 10000
# C4 added by amendment 010. C4 vs C3 isolates form; C3 vs C2 isolates
# normalisation; C2 vs C1 isolates grounding.
CONTRASTS = [("C3_kg_grounded", "C2_flat"),
             ("C3_kg_grounded", "C1_prompt_only"),
             ("C2_flat", "C1_prompt_only"),
             ("C4_graph_jsonld", "C3_kg_grounded"),
             ("C4_graph_jsonld", "C2_flat"),
             ("C4_graph_jsonld", "C1_prompt_only")]
METRICS = [
    ("coverage_strict", "H1 attribute coverage, strict matching"),
    ("coverage_lenient", "H1 attribute coverage, lenient matching"),
    ("contradiction_rate_strict", "H2 contradiction rate, strict"),
    ("contradiction_rate_lenient", "H2 contradiction rate, lenient"),
    ("task_compliance", "task compliance"),
    ("output_words", "output length (length control)"),
]


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]


# ---------------------------------------------------------------------------
section("1. LOAD")

if not os.path.exists("scores.csv"):
    sys.exit("scores.csv not found. Run build_11b_score.py first.")

rows = list(csv.DictReader(open("scores.csv")))
print(f"  scored rows: {len(rows)}")

excluded = [r for r in rows
            if r["condition"] == "C3_kg_grounded"
            and r.get("prompt_build") not in VALID_C3]
rows = [r for r in rows if r not in excluded]
print(f"  excluded (defective C3 prompt, amendment 005): {len(excluded)}")
print(f"  analysed: {len(rows)}")

for r in rows:
    for k, v in list(r.items()):
        if k in ("model", "condition", "item_id", "prompt_build"):
            continue
        try:
            r[k] = float(v) if v != "" else None
        except (ValueError, TypeError):
            r[k] = None

# index: model -> condition -> item -> row
idx = defaultdict(lambda: defaultdict(dict))
for r in rows:
    idx[r["model"]][r["condition"]][r["item_id"]] = r

for m in idx:
    print(f"    {m}: " + ", ".join(f"{c}={len(idx[m][c])}" for c in sorted(idx[m])))


# ---------------------------------------------------------------------------
section("2. SUBSET (amendment 005)")

subset = set()
if os.path.exists("prompt_difference_report.json"):
    pd_report = json.load(open("prompt_difference_report.json"))
    print(f"  graph contributions recorded: "
          f"{pd_report['graph_contributions']['union_testable']} by the earlier "
          f"union definition")

# Recompute the amendment-005 subset explicitly: translated colour or
# recovered material. Parent category is excluded as non-substantive.
if os.path.exists("mpkg-kg.ttl") and os.path.exists("sample_400.json"):
    from rdflib import Graph, Namespace
    from rdflib.namespace import RDF, SKOS
    MPKG = Namespace("https://w3id.org/mpkg/ontology#")
    SDO = Namespace("https://schema.org/")
    D = Namespace("https://w3id.org/mpkg/data/")
    g = Graph(); g.parse("mpkg-kg.ttl", format="turtle")
    sample = json.load(open("sample_400.json"))

    def en(f):
        return [it["value"] for it in (f or [])
                if isinstance(it, dict)
                and str(it.get("language_tag", "")).startswith("en_US")
                and it.get("value")]

    def lab(n):
        for l in g.objects(n, SKOS.prefLabel):
            return str(l)
        return str(n).rsplit("/", 1)[-1]

    for iid, rec in sample.items():
        prod = D[f"product/{iid}"]
        raw = {v.strip().lower() for v in en(rec.get("color"))}
        canon = {lab(c).strip().lower()
                 for c in g.objects(prod, MPKG.hasNormalizedColor)}
        if canon and not canon.issubset(raw):
            subset.add(iid)
    products = set(g.subjects(RDF.type, MPKG.Product))
    hf = {s for s in g.subjects(MPKG.hasFabricType, None) if s in products}
    hm = {s for s in g.subjects(SDO.material, None) if s in products}
    subset |= {str(s).rsplit("/", 1)[-1] for s in (hf - hm)}

print(f"  amendment-005 subset: {len(subset)} products")


# ---------------------------------------------------------------------------
section("3. PAIRED CONTRASTS")

rng = np.random.default_rng(SEED)


def paired_d(diff):
    sd = np.std(diff, ddof=1)
    return float(np.mean(diff) / sd) if sd > 0 else 0.0


def boot_ci(diff, n=N_BOOT):
    idxs = rng.integers(0, len(diff), size=(n, len(diff)))
    ds = []
    for row in idxs:
        s = diff[row]
        sd = np.std(s, ddof=1)
        ds.append(np.mean(s) / sd if sd > 0 else 0.0)
    return (float(np.percentile(ds, 2.5)), float(np.percentile(ds, 97.5)))


def contrast(model, a, b, metric, items=None):
    ca, cb = idx[model].get(a, {}), idx[model].get(b, {})
    common = sorted(set(ca) & set(cb))
    if items is not None:
        common = [i for i in common if i in items]
    if not common:
        return None
    # A metric may be absent if scores.csv came from an older scorer.
    probe = ca[common[0]]
    if metric not in probe:
        return None
    xa = [ca[i][metric] for i in common if ca[i].get(metric) is not None
          and cb[i].get(metric) is not None]
    xb = [cb[i][metric] for i in common if ca[i].get(metric) is not None
          and cb[i].get(metric) is not None]
    if len(xa) < 8:
        return None
    diff = np.array(xa, float) - np.array(xb, float)
    if np.allclose(diff, 0):
        return {"n": len(diff), "mean_a": float(np.mean(xa)),
                "mean_b": float(np.mean(xb)), "mean_diff": 0.0,
                "test": "none", "p": 1.0, "d": 0.0, "ci95": [0.0, 0.0],
                "note": "all paired differences are zero"}
    sw_p = float(stats.shapiro(diff)[1]) if 3 <= len(diff) <= 5000 else 0.0
    if sw_p > 0.05:
        test, p = "paired t", float(stats.ttest_rel(xa, xb)[1])
    else:
        test, p = "wilcoxon", float(stats.wilcoxon(xa, xb)[1])
    lo, hi = boot_ci(diff)
    return {"n": len(diff), "mean_a": float(np.mean(xa)),
            "mean_b": float(np.mean(xb)), "mean_diff": float(np.mean(diff)),
            "shapiro_p": sw_p, "test": test, "p": p,
            "p_bonferroni": min(1.0, p * len(CONTRASTS)),
            "significant_corrected": bool(p * len(CONTRASTS) < 0.05),
            "d": paired_d(diff), "ci95": [lo, hi]}


results = {"full": {}, "subset": {}}
for scope, items in (("full", None), ("subset", subset)):
    for model in sorted(idx):
        for a, b in CONTRASTS:
            for metric, desc in METRICS:
                r = contrast(model, a, b, metric, items)
                if r:
                    results[scope][f"{model}|{a}_vs_{b}|{metric}"] = r

print(f"  full-sample contrasts computed : {len(results['full'])}")
print(f"  subset contrasts computed      : {len(results['subset'])}")

print(f"\n  {'contrast':44s} {'n':>4s} {'diff':>8s} {'d':>7s} "
      f"{'p_bonf':>9s} {'test':>9s}")
for k in sorted(results["full"]):
    if "coverage_strict" not in k and "contradiction_rate_strict" not in k:
        continue
    r = results["full"][k]
    print(f"  {k[:44]:44s} {r['n']:4d} {r['mean_diff']:8.4f} "
          f"{r['d']:7.3f} {r.get('p_bonferroni', 1):9.2e} {r['test']:>9s}")


# ---------------------------------------------------------------------------
section("4. PER-GROUP (amendment 002)")

groups = {}
if os.path.exists("linked_asins.json"):
    linked = json.load(open("linked_asins.json"))
    counts = defaultdict(int)
    for r in rows:
        counts[linked.get(r["item_id"], "Unknown")] += 1
    usable_groups = {c for c, n in counts.items()
                     if n >= 10 * len(CONTRASTS) and c != "Unknown"}
    for cat in sorted(usable_groups):
        items = {i for i in linked if linked[i] == cat}
        for model in sorted(idx):
            r = contrast(model, "C2_flat", "C1_prompt_only",
                         "coverage_strict", items)
            if r:
                groups[f"{model}|{cat}"] = r
    print(f"  reporting groups: {len(usable_groups)}")
    for k in sorted(groups)[:10]:
        r = groups[k]
        print(f"    {k[:46]:46s} n={r['n']:3d} d={r['d']:6.3f}")
else:
    print("  linked_asins.json absent; per-group analysis skipped")


# ---------------------------------------------------------------------------
section("5. MANIFEST")

inputs = {}
for f in ("scores.csv", "sample_400.json", "mpkg-kg.ttl", "linked_asins.json",
          "prompt_difference_report.json", "scoring_report.json"):
    if os.path.exists(f):
        inputs[f] = {"sha256_16": sha(f), "bytes": os.path.getsize(f)}

manifest = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "protocol_version": "v1.9",
    "seed": SEED,
    "bootstrap_resamples": N_BOOT,
    "inputs": inputs,
    "n_scored_rows": len(rows) + len(excluded),
    "n_excluded_defective_c3": len(excluded),
    "n_analysed_rows": len(rows),
    "subset_size": len(subset),
    "subset_definition": ("normalised colour differing from the raw string, "
                          "or material recovered from fabric type "
                          "(amendment 005)"),
    "contrasts_full": results["full"],
    "contrasts_subset": results["subset"],
    "per_group": groups,
    "completeness": {m: {c: len(idx[m][c]) for c in idx[m]} for m in idx},
    "note": ("Partial run. Any contrast involving C3 is absent until the "
             "corrected generations exist." if not any(
                 "C3" in k for k in results["full"]) else "Includes C3."),
}
json.dump(manifest, open("results_manifest.json", "w"), indent=2, default=str)

lines = ["# Results tables", "",
         f"Protocol v1.9. Seed {SEED}. Generated "
         f"{manifest['generated_utc']}.", "",
         f"Analysed {len(rows)} rows; {len(excluded)} excluded as defective "
         f"C3 (amendment 005).", "",
         "## Full sample", "",
         "| model | contrast | metric | n | mean diff | d | 95% CI | p (Bonf.) | test |",
         "|---|---|---|---|---|---|---|---|---|"]
for k in sorted(results["full"]):
    m, c, met = k.split("|")
    r = results["full"][k]
    lines.append(f"| {m} | {c} | {met} | {r['n']} | {r['mean_diff']:.4f} | "
                 f"{r['d']:.3f} | [{r['ci95'][0]:.2f}, {r['ci95'][1]:.2f}] | "
                 f"{r.get('p_bonferroni', 1):.2e} | {r['test']} |")
if results["subset"]:
    lines += ["", f"## Preregistered subset (n = {len(subset)})", "",
              "| model | contrast | metric | n | mean diff | d | 95% CI | p (Bonf.) |",
              "|---|---|---|---|---|---|---|---|"]
    for k in sorted(results["subset"]):
        m, c, met = k.split("|")
        r = results["subset"][k]
        lines.append(f"| {m} | {c} | {met} | {r['n']} | {r['mean_diff']:.4f} | "
                     f"{r['d']:.3f} | [{r['ci95'][0]:.2f}, {r['ci95'][1]:.2f}] | "
                     f"{r.get('p_bonferroni', 1):.2e} |")
open("results_tables.md", "w").write("\n".join(lines) + "\n")

print(f"  written: results_manifest.json ({len(results['full'])} full, "
      f"{len(results['subset'])} subset contrasts)")
print("  written: results_tables.md")
print("\n  Every figure the manuscript cites must come from this manifest.")
print("  Input checksums are recorded so a number can always be traced to")
print("  the data that produced it.")
