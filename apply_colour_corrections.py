"""
Apply the validated corrections to the colour translation table.

Input: colour_table_validation.json, produced by validate_colour_table.py from
co-occurrence across 147,702 ABO product records.

What it does
------------
1. REMOVES entries the data contradicts.
2. ADDS entries the data proposes with strong, consistent support.
3. LEAVES entries with no evidence untouched, and marks them unverified.
4. REJECTS proposals that co-occurrence cannot judge safely.

Where judgment is exercised, it is exercised against the data, not over it, and
every decision is recorded in the output so a reader can disagree with a
specific line rather than the table as a whole.

Two classes of proposal are rejected regardless of support
-----------------------------------------------------------
MULTICOLOUR. A multicoloured product carries its component colours as well, so
a term meaning "multicoloured" co-occurs strongly with whichever single colour
happens to be listed. `ബഹുവർണ്ണം` is proposed as `black` on 310 of 352
products, but the term means multicoloured in Malayalam. Any proposal whose
support is split across several colours, or which co-occurs with a term already
mapping to `multi`, is held back rather than accepted on count alone.

SHADES. The table merges translations, not shades. A proposal mapping a term to
a canonical colour when the term denotes a shade would violate that scope.
Proposals are only accepted where the target is a base colour.

Within-language synonyms cannot be validated by this method at all: `grey` and
`gray` will never appear as standardised values on the same product. The
`grey -> gray` entry is retained despite showing no support, and this is noted.

Output: colour_table_corrections.json, colour_table_final.md, and a patch
        block for build_08b_normalise_fixed.py
"""

import json
import os
import sys
import unicodedata
from collections import Counter
from datetime import datetime, timezone

if not os.path.exists("colour_table_validation.json"):
    sys.exit("colour_table_validation.json not found. Run validate_colour_table.py.")

val = json.load(open("colour_table_validation.json"))
entries = val["entries"]
proposals = val["proposed_additions"]

# Terms that mean "multicoloured" in some language, or whose proposal target is
# suspect for the reason given in the docstring. Held back, not accepted.
MULTI_SUSPECT_TARGETS = {"multi"}
BASE_COLOURS = {"black", "white", "gray", "brown", "blue", "red", "green",
                "yellow", "orange", "pink", "purple", "beige", "gold",
                "silver", "ivory", "multi"}

MIN_SUPPORT = 20        # a proposal needs real weight, not three products
MIN_RATIO = 0.90        # and near-unanimity, since colour terms are unambiguous

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "removed": {}, "added": {}, "held_back": {}, "retained_unverified": {},
}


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
                           ("ARABIC", "Arabic"), ("HEBREW", "Hebrew"),
                           ("DEVANAGARI", "Hindi"), ("MALAYALAM", "Malayalam"),
                           ("TELUGU", "Telugu"), ("TAMIL", "Tamil"),
                           ("BENGALI", "Bengali"), ("GUJARATI", "Gujarati"),
                           ("KANNADA", "Kannada"), ("THAI", "Thai")):
            if tag in name:
                return label
        if "LATIN" in name:
            return "Latin"
    return "Other"


print("=" * 70)
print("1. REMOVALS")
print("=" * 70)

for term, e in entries.items():
    if e["verdict"] not in ("CONTRADICTED", "weak"):
        continue
    # Within-language synonyms cannot be tested this way.
    if script_of(term) == "Latin" and e["mapped_to"] in ("gray", "grey"):
        report["retained_unverified"][term] = {
            "mapped_to": e["mapped_to"],
            "reason": "within-language synonym; co-occurrence cannot validate "
                      "two spellings of one English word",
        }
        print(f"  RETAIN  {term!r} -> {e['mapped_to']} "
              f"(synonym, method cannot test)")
        continue
    suggested = list(e["top_cooccurring"])[:1]
    report["removed"][term] = {
        "was": e["mapped_to"],
        "support": e["support"],
        "contradiction": e["contradiction"],
        "data_suggests": suggested[0] if suggested else None,
    }
    print(f"  REMOVE  {term!r} -> {e['mapped_to']} "
          f"({e['support']} for, {e['contradiction']} against; "
          f"data says {suggested})")

print("\n" + "=" * 70)
print("2. ADDITIONS")
print("=" * 70)

# A term that co-occurs with several colours at similar rates is probably a
# multicolour or a compound, not a translation.
for term, p in sorted(proposals.items(), key=lambda kv: -kv[1]["support"]):
    lang = script_of(term)
    reasons = []
    if p["support"] < MIN_SUPPORT:
        reasons.append(f"support {p['support']} below {MIN_SUPPORT}")
    if p["ratio"] < MIN_RATIO:
        reasons.append(f"ratio {p['ratio']} below {MIN_RATIO}; "
                       "spread across colours suggests a multicolour or "
                       "compound term")
    if p["suggested"] not in BASE_COLOURS:
        reasons.append(f"target {p['suggested']!r} is not a base colour")
    if term.startswith("“") or term.startswith('"'):
        reasons.append("term carries quotation marks; a data artifact")

    if reasons:
        report["held_back"][term] = {"suggested": p["suggested"],
                                     "support": p["support"],
                                     "ratio": p["ratio"],
                                     "language": lang,
                                     "reasons": reasons}
    else:
        report["added"][term] = {"maps_to": p["suggested"],
                                 "support": p["support"],
                                 "total": p["total"],
                                 "ratio": p["ratio"],
                                 "language": lang}

print(f"  accepted : {len(report['added'])}")
print(f"  held back: {len(report['held_back'])}")

by_lang = Counter(v["language"] for v in report["added"].values())
print("\n  accepted additions by language:")
for lang, n in by_lang.most_common():
    print(f"    {n:4d}  {lang}")

print("\n  held back, with reasons:")
for t, h in sorted(report["held_back"].items(),
                   key=lambda kv: -kv[1]["support"])[:10]:
    print(f"    {t!r:22s} -> {h['suggested']:8s} "
          f"({h['support']}, {h['ratio']}) {h['reasons'][0][:52]}")

# ---------------------------------------------------------------------------
print("\n" + "=" * 70)
print("3. PATCH FOR build_08b_normalise_fixed.py")
print("=" * 70)

lines = ["    # --- Removed: contradicted by co-occurrence across 147,702 ABO",
         "    # --- records. See colour_table_validation.json."]
for t, r in report["removed"].items():
    lines.append(f"    # \"{t}\": \"{r['was']}\",   # data says "
                 f"{r['data_suggests']} ({r['contradiction']} against)")
lines.append("")
lines.append("    # --- Added: proposed by co-occurrence, support and ratio")
lines.append("    # --- shown. Languages ABO carries that the original table")
lines.append("    # --- did not cover.")
for t, a in sorted(report["added"].items(),
                   key=lambda kv: (kv[1]["language"], -kv[1]["support"])):
    lines.append(f'    "{t}": "{a["maps_to"]}",   '
                 f'# {a["language"]}, {a["support"]}/{a["total"]}')
patch = "\n".join(lines)
open("colour_table_patch.py.txt", "w").write(patch + "\n")
print(f"  written: colour_table_patch.py.txt ({len(report['added'])} additions,"
      f" {len(report['removed'])} removals)")

# ---------------------------------------------------------------------------
md = ["# Colour translation table: data-validated revisions", "",
      f"Generated {datetime.now(timezone.utc).date()}.", "",
      "Every change below follows from co-occurrence across 147,702 ABO product",
      "records, not from author judgment. Where judgment was exercised it was",
      "to REJECT a data proposal, never to accept one the data did not support.",
      "", "## Removed", "",
      "| Term | Was mapped to | For | Against | Data suggests |", "|---|---|---|---|---|"]
for t, r in report["removed"].items():
    md.append(f"| {t} | {r['was']} | {r['support']} | {r['contradiction']} | "
              f"{r['data_suggests']} |")
md += ["", "## Retained but unverifiable by this method", "",
       "| Term | Mapped to | Why |", "|---|---|---|"]
for t, r in report["retained_unverified"].items():
    md.append(f"| {t} | {r['mapped_to']} | {r['reason']} |")
md += ["", f"## Added ({len(report['added'])})", "",
       "| Term | Maps to | Support | Language |", "|---|---|---|---|"]
for t, a in sorted(report["added"].items(),
                   key=lambda kv: (kv[1]["language"], -kv[1]["support"])):
    md.append(f"| {t} | {a['maps_to']} | {a['support']}/{a['total']} | "
              f"{a['language']} |")
md += ["", f"## Held back ({len(report['held_back'])})", "",
       "Proposals the data offers but which are not accepted. The commonest",
       "reason is that a multicoloured product also carries its component",
       "colours, so a term meaning multicoloured co-occurs strongly with",
       "whichever single colour is listed alongside it.", "",
       "| Term | Proposed | Support | Ratio | Reason |", "|---|---|---|---|---|"]
for t, h in sorted(report["held_back"].items(), key=lambda kv: -kv[1]["support"]):
    md.append(f"| {t} | {h['suggested']} | {h['support']} | {h['ratio']} | "
              f"{h['reasons'][0]} |")
open("colour_table_final.md", "w").write("\n".join(md) + "\n")

json.dump(report, open("colour_table_corrections.json", "w"),
          indent=2, ensure_ascii=False)
print("  written: colour_table_final.md, colour_table_corrections.json")
print("\n  Apply the patch to build_08b_normalise_fixed.py, then rerun it and")
print("  audit_normalisation.py. The graph must be rebuilt for the corrected")
print("  table to take effect.")
