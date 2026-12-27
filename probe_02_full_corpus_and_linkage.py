"""
Phase 1c: Full-corpus ABO statistics and a definitive linkage test.

Why this exists
---------------
probe_01 returned zero overlap between ABO item_ids and Amazon Reviews
parent_asin values. That result was biased toward zero for two reasons:

  (a) category mismatch. ABO shard 7 is dominated by phone cases; the review
      file tested was All_Beauty.
  (b) identifier space mismatch. meta_categories files key on parent_asin,
      which denotes a variant family. ABO item_id is a child ASIN. These are
      different identifier spaces.

This script removes both confounds:
  - uses ALL ABO shards, not one
  - tests against asin2category.json, which is corpus-wide
  - tests against child-level `asin` fields, not only parent_asin
  - tests against a category chosen to match ABO content

It also produces the corpus-wide statistics the sampling design needs, since
shard 7 showed 43 percent CELLULAR_PHONE_CASE and stratification is therefore
mandatory.

Assumes probe_01 already downloaded abo-listings.tar into /content/probe_work.

Output: probe_report_02.json
"""

import gzip
import io
import json
import os
import tarfile
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

import requests

WORK = "/content/probe_work"
os.makedirs(WORK, exist_ok=True)

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "abo_corpus": {},
    "linkage": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


# ---------------------------------------------------------------------------
# A. Full ABO corpus: ids, field fill rates, category distribution per shard
# ---------------------------------------------------------------------------
section("A. FULL ABO CORPUS")

ABO_TAR = os.path.join(WORK, "abo-listings.tar")
if not os.path.exists(ABO_TAR):
    print("  abo-listings.tar not cached; downloading")
    urllib.request.urlretrieve(
        "https://amazon-berkeley-objects.s3.amazonaws.com/archives/abo-listings.tar",
        ABO_TAR,
    )

abo_ids = set()
field_counts = Counter()
n_records = 0
pt_global = Counter()
pt_by_shard = defaultdict(Counter)
readme_text = None


def first_value(v):
    """ABO fields are usually lists of {language_tag, value} dicts."""
    if isinstance(v, list) and v:
        h = v[0]
        return h.get("value") if isinstance(h, dict) else str(h)
    if isinstance(v, str):
        return v
    return None


with tarfile.open(ABO_TAR) as tf:
    for m in tf.getnames():
        if m.endswith("README.md") and readme_text is None:
            try:
                readme_text = tf.extractfile(m).read().decode("utf-8", "replace")
            except Exception:
                pass

    shards = sorted(m for m in tf.getnames() if m.endswith(".json.gz"))
    print(f"  {len(shards)} shards")
    for shard in shards:
        key = shard.split("/")[-1]
        raw = tf.extractfile(shard).read()
        with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8") as gz:
            for line in gz:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                n_records += 1
                for k in rec:
                    field_counts[k] += 1
                iid = rec.get("item_id")
                if iid:
                    abo_ids.add(str(iid))
                pt = first_value(rec.get("product_type"))
                if pt:
                    pt_global[pt] += 1
                    pt_by_shard[key][pt] += 1
        print(f"    {key}: cumulative {n_records} records")

REPORT["abo_corpus"]["n_records"] = n_records
REPORT["abo_corpus"]["n_unique_item_ids"] = len(abo_ids)
REPORT["abo_corpus"]["n_shards"] = len(shards)
REPORT["abo_corpus"]["field_fill_rate"] = {
    k: round(c / n_records, 4) for k, c in field_counts.most_common()
}
REPORT["abo_corpus"]["n_distinct_product_types"] = len(pt_global)
REPORT["abo_corpus"]["product_type_top40"] = dict(pt_global.most_common(40))

# Concentration per shard documents the imbalance for the sampling design.
conc = {}
for shard, counter in pt_by_shard.items():
    tot = sum(counter.values())
    top, topn = counter.most_common(1)[0]
    conc[shard] = {
        "n": tot,
        "top_type": top,
        "top_share": round(topn / tot, 4),
        "n_types": len(counter),
    }
REPORT["abo_corpus"]["per_shard_concentration"] = conc

if readme_text:
    REPORT["abo_corpus"]["readme_excerpt"] = readme_text[:3000]

print(f"\n  total records: {n_records}")
print(f"  unique item_ids: {len(abo_ids)}")
print(f"  distinct product_type values: {len(pt_global)}")
print("\n  top 15 product types corpus-wide:")
for k, c in pt_global.most_common(15):
    print(f"    {c:7d}  {c/n_records:6.2%}  {k}")

print("\n  per-shard dominant category share:")
for shard in sorted(conc):
    d = conc[shard]
    print(f"    {shard:22s} n={d['n']:6d}  {d['top_share']:6.1%}  {d['top_type']}")


# ---------------------------------------------------------------------------
# B. Linkage test 1: asin2category.json (corpus-wide identifier map)
# ---------------------------------------------------------------------------
section("B. LINKAGE TEST 1: asin2category.json")

try:
    from huggingface_hub import hf_hub_download

    print("  downloading asin2category.json")
    p = hf_hub_download(
        repo_id="McAuley-Lab/Amazon-Reviews-2023",
        filename="asin2category.json",
        repo_type="dataset",
        local_dir=WORK,
    )
    size_mb = os.path.getsize(p) / 1e6
    print(f"  {size_mb:.1f} MB")
    with open(p, "r", encoding="utf-8") as fh:
        a2c = json.load(fh)
    keys = set(a2c.keys())
    overlap = abo_ids & keys
    REPORT["linkage"]["asin2category"] = {
        "file_mb": round(size_mb, 1),
        "n_keys": len(keys),
        "n_abo_ids": len(abo_ids),
        "n_overlap": len(overlap),
        "overlap_rate_of_abo": round(len(overlap) / max(len(abo_ids), 1), 4),
        "overlap_examples": sorted(overlap)[:15],
        "category_distribution_of_overlap": dict(
            Counter(a2c[i] for i in list(overlap)[:50000]).most_common(20)
        ),
    }
    print(f"  asin2category keys: {len(keys)}")
    print(f"  OVERLAP: {len(overlap)} of {len(abo_ids)} ABO ids "
          f"({len(overlap)/max(len(abo_ids),1):.2%})")
    if overlap:
        print(f"  examples: {sorted(overlap)[:5]}")
        for k, c in Counter(a2c[i] for i in list(overlap)[:50000]).most_common(10):
            print(f"    {c:6d}  {k}")
except Exception as exc:
    REPORT["linkage"]["asin2category_error"] = f"{type(exc).__name__}: {exc}"
    print(f"  ERROR: {exc}")


# ---------------------------------------------------------------------------
# C. Linkage test 2: child-level `asin` in review records, matched category
# ---------------------------------------------------------------------------
section("C. LINKAGE TEST 2: child ASIN in review records")

# Categories chosen to match ABO content rather than an arbitrary one.
CANDIDATE_REVIEW_FILES = [
    "raw/review_categories/Cell_Phones_and_Accessories.jsonl",
    "raw/review_categories/Clothing_Shoes_and_Jewelry.jsonl",
    "raw/review_categories/Home_and_Kitchen.jsonl",
]

REPORT["linkage"]["child_asin"] = {}
try:
    from huggingface_hub import HfApi

    api = HfApi()
    info = api.dataset_info("McAuley-Lab/Amazon-Reviews-2023")
    available = {s.rfilename for s in (info.siblings or [])}
    REPORT["linkage"]["review_dir_listing"] = sorted(
        f for f in available if f.startswith("raw/")
    )[:40]

    targets = [f for f in CANDIDATE_REVIEW_FILES if f in available]
    if not targets:
        # Fall back to whatever review-like files actually exist.
        targets = sorted(
            f for f in available
            if f.startswith("raw/") and "review" in f.lower()
        )[:2]
        print("  expected paths absent; using discovered paths instead")
    print(f"  testing: {targets}")

    for target in targets[:2]:
        try:
            print(f"\n  streaming {target} (first 200k lines)")
            url = (
                "https://huggingface.co/datasets/McAuley-Lab/"
                f"Amazon-Reviews-2023/resolve/main/{target}"
            )
            child_ids, parent_ids = set(), set()
            fields = None
            with requests.get(url, stream=True, timeout=300) as r:
                r.raise_for_status()
                for i, bline in enumerate(r.iter_lines()):
                    if i >= 200000:
                        break
                    if not bline:
                        continue
                    try:
                        rec = json.loads(bline.decode("utf-8", "replace"))
                    except json.JSONDecodeError:
                        continue
                    if fields is None:
                        fields = list(rec.keys())
                    if rec.get("asin"):
                        child_ids.add(str(rec["asin"]))
                    if rec.get("parent_asin"):
                        parent_ids.add(str(rec["parent_asin"]))

            oc = abo_ids & child_ids
            op = abo_ids & parent_ids
            REPORT["linkage"]["child_asin"][target] = {
                "fields": fields,
                "n_child_ids": len(child_ids),
                "n_parent_ids": len(parent_ids),
                "n_overlap_child": len(oc),
                "n_overlap_parent": len(op),
                "overlap_child_examples": sorted(oc)[:10],
            }
            print(f"    fields: {fields}")
            print(f"    child asins sampled: {len(child_ids)}, overlap: {len(oc)}")
            print(f"    parent asins sampled: {len(parent_ids)}, overlap: {len(op)}")
        except Exception as exc:
            REPORT["linkage"]["child_asin"][target] = {
                "error": f"{type(exc).__name__}: {exc}"
            }
            print(f"    ERROR: {exc}")
except Exception as exc:
    REPORT["linkage"]["child_asin_error"] = f"{type(exc).__name__}: {exc}"
    print(f"  ERROR: {exc}")


# ---------------------------------------------------------------------------
# D. Write
# ---------------------------------------------------------------------------
section("REPORT")
out = os.path.abspath("probe_report_02.json")
with open(out, "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)
print(f"  written: {out}")
print("\n  Decision rule:")
print("    asin2category overlap >= ~5% of ABO ids -> personalization stays")
print("    overlap near zero in BOTH tests        -> personalization is dropped")
