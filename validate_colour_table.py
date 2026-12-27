"""
Validate the colour translation table against the data itself.

The problem
-----------
The colour translation table is author-supplied and spans six writing systems.
It has not been checked by native speakers, and no native speakers are
available. Author judgment alone is not an adequate basis for a controlled
vocabulary published in an appendix.

The solution
------------
ABO records colour as language-tagged entries, each carrying its own
`standardized_values`. A single product often has colour entries in several
languages. When one product carries an `en_US` colour standardising to "black"
and a `zh_CN` colour standardising to "黑色", the dataset is asserting that both
terms describe the same physical object.

Aggregated across the full corpus of 147,702 products, co-occurrence on the
same product is empirical evidence for a translation, independent of any
author's judgment. This script measures it.

What it reports, for every entry in the table
---------------------------------------------
  support      products where the term co-occurs with its mapped English term
  contradiction products where it co-occurs with a DIFFERENT English colour
  ratio        support / (support + contradiction)

An entry with high support and no contradiction is confirmed by the data. An
entry with contradictions is flagged for inspection. An entry with no evidence
either way is reported as unverified, which is honest and is not the same as
wrong.

It also proposes mappings for terms the table does not cover, derived purely
from co-occurrence, which is how a missing translation surfaces without anyone
needing to read the language.

Requires abo-listings.tar (downloaded if absent) and
build_08b_normalise_fixed.py. Roughly 90 MB and a couple of minutes.

Output: colour_table_validation.json, colour_table_validation.md
"""

import gzip
import io
import json
import os
import re
import sys
import tarfile
import unicodedata
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

WORK = "/content/probe_work"
ABO_URL = ("https://amazon-berkeley-objects.s3.amazonaws.com/"
           "archives/abo-listings.tar")
SCRIPT = "build_08b_normalise_fixed.py"

if not os.path.exists(SCRIPT):
    sys.exit(f"{SCRIPT} not found.")

src = open(SCRIPT).read()
start = src.find("COLOUR_TRANSLATIONS = {")
end = src.find("\n}", start)
ns = {}
exec(src[start:end + 2], ns)
TABLE = ns["COLOUR_TRANSLATIONS"]

start = src.find("CANONICAL_COLOURS = {")
end = src.find("\n}", start)
exec(src[start:end + 2], ns)
CANON = ns["CANONICAL_COLOURS"]

print(f"table entries    : {len(TABLE)}")
print(f"canonical colours: {len(CANON)}")


def canon_s(s):
    return re.sub(r"\s+", " ", str(s).strip().lower())


def script_of(term):
    for ch in term:
        if not ch.isalpha():
            continue
        try:
            name = unicodedata.name(ch)
        except ValueError:
            continue
        for tag, label in (("CJK", "Chinese"), ("HIRAGANA", "Japanese"),
                           ("KATAKANA", "Japanese"), ("HANGUL", "Korean"),
                           ("ARABIC", "Arabic"), ("HEBREW", "Hebrew")):
            if tag in name:
                return label
        if "LATIN" in name:
            return "Latin"
    return "Other"


# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("READING FULL ABO CORPUS")
print("=" * 70)

os.makedirs(WORK, exist_ok=True)
tar_path = os.path.join(WORK, "abo-listings.tar")
if not os.path.exists(tar_path):
    print("  downloading abo-listings.tar (87 MB)")
    urllib.request.urlretrieve(ABO_URL, tar_path)

# product -> set of standardized colour values, across all languages
per_product = []
n_records = 0
with tarfile.open(tar_path) as tf:
    for shard in sorted(m for m in tf.getnames() if m.endswith(".json.gz")):
        raw = tf.extractfile(shard).read()
        with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8") as gz:
            for line in gz:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                n_records += 1
                vals = set()
                for c in (rec.get("color") or []):
                    if isinstance(c, dict):
                        for sv in (c.get("standardized_values") or []):
                            vals.add(canon_s(sv))
                if len(vals) > 1:
                    per_product.append(vals)

print(f"  records read                       : {n_records}")
print(f"  products with 2+ standardised values: {len(per_product)}")

# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("CO-OCCURRENCE EVIDENCE")
print("=" * 70)

# For each non-English term, which canonical English colours share a product?
cooc = defaultdict(Counter)
for vals in per_product:
    english = {v for v in vals if v in CANON}
    foreign = vals - english
    for f in foreign:
        for e in english:
            cooc[f][e] += 1

print(f"  terms with co-occurrence evidence: {len(cooc)}")

results = {}
confirmed = contradicted = unverified = 0
for term, mapped in sorted(TABLE.items()):
    ev = cooc.get(term, Counter())
    support = ev.get(mapped, 0)
    contra = sum(n for e, n in ev.items() if e != mapped)
    total = support + contra
    entry = {
        "mapped_to": mapped,
        "script": script_of(term),
        "support": support,
        "contradiction": contra,
        "ratio": round(support / total, 3) if total else None,
        "top_cooccurring": dict(ev.most_common(4)),
    }
    if total == 0:
        entry["verdict"] = "no evidence"
        unverified += 1
    elif support == 0:
        entry["verdict"] = "CONTRADICTED"
        contradicted += 1
    elif support / total >= 0.6:
        entry["verdict"] = "confirmed"
        confirmed += 1
    else:
        entry["verdict"] = "weak"
        contradicted += 1
    results[term] = entry

print(f"\n  confirmed    : {confirmed}")
print(f"  contradicted or weak: {contradicted}")
print(f"  no evidence  : {unverified}")

flagged = {t: e for t, e in results.items()
           if e["verdict"] in ("CONTRADICTED", "weak")}
if flagged:
    print("\n  ENTRIES NEEDING ATTENTION:")
    for t, e in sorted(flagged.items(), key=lambda kv: -kv[1]["contradiction"]):
        print(f"    {t!r:16s} -> {e['mapped_to']:10s} "
              f"support {e['support']:4d}  against {e['contradiction']:4d}  "
              f"data suggests {list(e['top_cooccurring'])[:2]}")

# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("MISSING ENTRIES THE DATA PROPOSES")
print("=" * 70)

proposals = {}
for term, ev in cooc.items():
    if term in TABLE or term in CANON:
        continue
    if script_of(term) == "Latin" and len(term) < 4:
        continue
    top, n = ev.most_common(1)[0]
    total = sum(ev.values())
    if n >= 3 and n / total >= 0.6:
        proposals[term] = {"suggested": top, "support": n, "total": total,
                           "ratio": round(n / total, 3),
                           "script": script_of(term)}

print(f"  terms the table lacks, with clear co-occurrence: {len(proposals)}")
for t, p in sorted(proposals.items(), key=lambda kv: -kv[1]["support"])[:15]:
    print(f"    {t!r:20s} -> {p['suggested']:10s} "
          f"({p['support']}/{p['total']}, {p['script']})")

# ---------------------------------------------------------------------------
report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "method": (
        "Each ABO product may carry colour entries in several languages, each "
        "with its own standardized_values. Co-occurrence of a non-English term "
        "and an English canonical colour on the same product is treated as "
        "evidence that they describe the same colour. Aggregated over the full "
        "corpus this validates the translation table without requiring a "
        "reader of each language."
    ),
    "records_read": n_records,
    "products_with_multiple_values": len(per_product),
    "confirmed": confirmed,
    "contradicted_or_weak": contradicted,
    "no_evidence": unverified,
    "entries": results,
    "proposed_additions": proposals,
}
json.dump(report, open("colour_table_validation.json", "w"),
          indent=2, ensure_ascii=False)

lines = ["# Colour translation table: validation against ABO", "",
         f"Generated {datetime.now(timezone.utc).date()}.", "",
         report["method"], "",
         f"Corpus: {n_records} product records, of which "
         f"{len(per_product)} carry more than one standardised colour value.",
         "",
         f"- confirmed: {confirmed}",
         f"- contradicted or weak: {contradicted}",
         f"- no evidence either way: {unverified}",
         "",
         "| Term | Mapped to | Script | Support | Against | Verdict |",
         "|---|---|---|---|---|---|"]
for t, e in sorted(results.items(), key=lambda kv: (kv[1]["verdict"], kv[0])):
    lines.append(f"| {t} | {e['mapped_to']} | {e['script']} | {e['support']} | "
                 f"{e['contradiction']} | {e['verdict']} |")
if proposals:
    lines += ["", "## Mappings the data proposes but the table lacks", "",
              "| Term | Suggested | Support | Script |", "|---|---|---|---|"]
    for t, p in sorted(proposals.items(), key=lambda kv: -kv[1]["support"]):
        lines.append(f"| {t} | {p['suggested']} | {p['support']}/{p['total']} "
                     f"| {p['script']} |")
open("colour_table_validation.md", "w").write("\n".join(lines) + "\n")

print("\n  written: colour_table_validation.json, colour_table_validation.md")
print("\n  Entries with no evidence are reported as unverified, which is not")
print("  the same as wrong. Entries marked CONTRADICTED should be corrected")
print("  or removed before the appendix is final.")
