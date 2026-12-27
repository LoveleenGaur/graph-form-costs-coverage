"""
Phase 1b: Schema inspection and identifier linkage probe.

Purpose
-------
Three assumptions in the study design are still unverified. This script tests
each one empirically and reports what it finds. It does not assume any schema.

  Q1. What is the actual ABO listings schema, and how well populated are the
      fields the knowledge graph needs?
  Q2. Do ABO item identifiers join to Amazon Reviews 2023 ASINs? The
      personalization layer is only feasible if they do.
  Q3. What are the real WDC Products download paths and gold-standard splits?

Downloads roughly 90 MB. Does not fetch the 3.25 GB image archive.

Run in Colab after probe_00:
    exec(open('probe_01_schema_and_linkage.py').read())

Output
------
probe_report_01.json
"""

import gzip
import io
import json
import os
import re
import tarfile
import urllib.request
from collections import Counter
from datetime import datetime, timezone

import requests

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "q1_abo_schema": {},
    "q2_linkage": {},
    "q3_wdc_paths": {},
}

WORK = "/content/probe_work"
os.makedirs(WORK, exist_ok=True)


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def download(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print(f"  cached: {dest}")
        return dest
    print(f"  downloading {url}")
    urllib.request.urlretrieve(url, dest)
    print(f"  saved {os.path.getsize(dest)/1e6:.1f} MB")
    return dest


# ---------------------------------------------------------------------------
# Q1. ABO listings schema
# ---------------------------------------------------------------------------
section("Q1. ABO LISTINGS SCHEMA")

ABO_LISTINGS = "https://amazon-berkeley-objects.s3.amazonaws.com/archives/abo-listings.tar"
abo_records = []

try:
    tar_path = download(ABO_LISTINGS, os.path.join(WORK, "abo-listings.tar"))

    with tarfile.open(tar_path) as tf:
        members = tf.getnames()
        REPORT["q1_abo_schema"]["tar_members"] = members[:40]
        REPORT["q1_abo_schema"]["n_tar_members"] = len(members)
        print(f"  tar contains {len(members)} members")
        for m in members[:15]:
            print(f"    {m}")

        json_members = [m for m in members if m.endswith(".json.gz")]
        REPORT["q1_abo_schema"]["n_json_gz"] = len(json_members)

        # Read one shard fully; that is enough to characterize the schema.
        if json_members:
            shard = json_members[0]
            REPORT["q1_abo_schema"]["shard_read"] = shard
            fh = tf.extractfile(shard)
            with gzip.open(io.BytesIO(fh.read()), "rt", encoding="utf-8") as gz:
                for line in gz:
                    line = line.strip()
                    if line:
                        abo_records.append(json.loads(line))
            print(f"  read {len(abo_records)} records from {shard}")
except Exception as exc:
    REPORT["q1_abo_schema"]["error"] = f"{type(exc).__name__}: {exc}"
    print(f"  ERROR: {exc}")

if abo_records:
    n = len(abo_records)
    field_counts = Counter()
    for rec in abo_records:
        for k in rec:
            field_counts[k] += 1

    REPORT["q1_abo_schema"]["n_records_in_shard"] = n
    REPORT["q1_abo_schema"]["field_fill_rate"] = {
        k: round(c / n, 4) for k, c in field_counts.most_common()
    }

    print(f"\n  field fill rates over {n} records:")
    for k, c in field_counts.most_common():
        print(f"    {c/n:6.1%}  {k}")

    # Sample record with long string values truncated, for readability.
    sample = abo_records[0]

    def truncate(o, lim=180):
        if isinstance(o, str):
            return o[:lim] + ("..." if len(o) > lim else "")
        if isinstance(o, list):
            return [truncate(x, lim) for x in o[:3]]
        if isinstance(o, dict):
            return {k: truncate(v, lim) for k, v in o.items()}
        return o

    REPORT["q1_abo_schema"]["sample_record"] = truncate(sample)

    # Product type distribution drives the category-balance analysis.
    pt = Counter()
    for rec in abo_records:
        v = rec.get("product_type")
        if isinstance(v, list) and v:
            val = v[0].get("value") if isinstance(v[0], dict) else str(v[0])
            pt[val] += 1
        elif isinstance(v, str):
            pt[v] += 1
    REPORT["q1_abo_schema"]["product_type_top20"] = dict(pt.most_common(20))
    print(f"\n  distinct product_type values in shard: {len(pt)}")
    for k, c in pt.most_common(10):
        print(f"    {c:6d}  {k}")


# ---------------------------------------------------------------------------
# Q2. Identifier linkage: ABO item_id vs Amazon Reviews ASIN
# ---------------------------------------------------------------------------
section("Q2. ABO TO AMAZON REVIEWS IDENTIFIER LINKAGE")

ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")

abo_ids = set()
if abo_records:
    id_field = None
    for cand in ("item_id", "asin", "id"):
        if cand in abo_records[0]:
            id_field = cand
            break
    REPORT["q2_linkage"]["abo_id_field"] = id_field
    if id_field:
        abo_ids = {str(r[id_field]) for r in abo_records if r.get(id_field)}
        looks_asin = sum(1 for i in abo_ids if ASIN_RE.match(i))
        REPORT["q2_linkage"]["n_abo_ids"] = len(abo_ids)
        REPORT["q2_linkage"]["abo_id_examples"] = sorted(abo_ids)[:10]
        REPORT["q2_linkage"]["frac_matching_asin_pattern"] = round(
            looks_asin / max(len(abo_ids), 1), 4
        )
        print(f"  ABO id field: {id_field}")
        print(f"  {len(abo_ids)} ids, {looks_asin/max(len(abo_ids),1):.1%} match ASIN pattern")
        print(f"  examples: {sorted(abo_ids)[:5]}")

# List the Amazon Reviews repo and find metadata files.
hf_meta_files = []
try:
    from huggingface_hub import HfApi, hf_hub_download

    api = HfApi()
    info = api.dataset_info("McAuley-Lab/Amazon-Reviews-2023")
    all_files = [s.rfilename for s in (info.siblings or [])]
    REPORT["q2_linkage"]["hf_n_files"] = len(all_files)

    # Group by top-level directory so we learn the repo layout.
    layout = Counter(f.split("/")[0] for f in all_files)
    REPORT["q2_linkage"]["hf_layout"] = dict(layout)
    print(f"\n  Amazon Reviews repo layout ({len(all_files)} files):")
    for k, c in layout.most_common():
        print(f"    {c:5d}  {k}/")

    hf_meta_files = [f for f in all_files if "meta" in f.lower()]
    REPORT["q2_linkage"]["hf_meta_file_examples"] = hf_meta_files[:20]
    print(f"\n  files with 'meta' in path: {len(hf_meta_files)}")
    for f in hf_meta_files[:10]:
        print(f"    {f}")
except Exception as exc:
    REPORT["q2_linkage"]["hf_error"] = f"{type(exc).__name__}: {exc}"
    print(f"  ERROR listing HF repo: {exc}")

# Pull one small metadata file and test overlap.
if hf_meta_files and abo_ids:
    # Prefer a small category to keep the download light.
    preferred = [f for f in hf_meta_files
                 if any(c in f for c in ("All_Beauty", "Appliances", "Amazon_Fashion"))]
    target = (preferred or hf_meta_files)[0]
    REPORT["q2_linkage"]["hf_meta_file_tested"] = target
    print(f"\n  downloading {target}")
    try:
        path = hf_hub_download(
            repo_id="McAuley-Lab/Amazon-Reviews-2023",
            filename=target,
            repo_type="dataset",
            local_dir=WORK,
        )
        review_ids = set()
        first = None
        opener = gzip.open if path.endswith(".gz") else open
        with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i >= 60000:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if first is None:
                    first = list(rec.keys())
                for cand in ("parent_asin", "asin"):
                    if rec.get(cand):
                        review_ids.add(str(rec[cand]))

        REPORT["q2_linkage"]["review_meta_fields"] = first
        REPORT["q2_linkage"]["n_review_ids_sampled"] = len(review_ids)
        overlap = abo_ids & review_ids
        REPORT["q2_linkage"]["n_overlap"] = len(overlap)
        REPORT["q2_linkage"]["overlap_examples"] = sorted(overlap)[:10]
        print(f"  review metadata fields: {first}")
        print(f"  sampled {len(review_ids)} review ids")
        print(f"  OVERLAP WITH ABO SHARD: {len(overlap)}")
        if overlap:
            print(f"  examples: {sorted(overlap)[:5]}")
        else:
            print("  No overlap in this shard/category pair. This is not yet")
            print("  conclusive, but it is the result that matters most.")
    except Exception as exc:
        REPORT["q2_linkage"]["overlap_error"] = f"{type(exc).__name__}: {exc}"
        print(f"  ERROR: {exc}")


# ---------------------------------------------------------------------------
# Q3. WDC Products download paths
# ---------------------------------------------------------------------------
section("Q3. WDC PRODUCTS DOWNLOAD PATHS")

WDC_PAGES = [
    "https://webdatacommons.org/largescaleproductcorpus/wdc-products/",
    "https://webdatacommons.org/largescaleproductcorpus/v2/index.html",
]

for page in WDC_PAGES:
    entry = {}
    try:
        r = requests.get(page, timeout=45)
        entry["status"] = r.status_code
        html = r.text
        links = re.findall(r'href=["\']([^"\']+)["\']', html)
        data_links = [
            l for l in links
            if re.search(r"\.(zip|gz|json|csv|tsv|pkl|txt|7z)$", l, re.I)
        ]
        entry["n_links"] = len(links)
        entry["data_links"] = data_links[:60]
        print(f"\n  {page}")
        print(f"    status {r.status_code}, {len(data_links)} data links")
        for l in data_links[:25]:
            print(f"      {l}")
    except Exception as exc:
        entry["error"] = f"{type(exc).__name__}: {exc}"
        print(f"  ERROR on {page}: {exc}")
    REPORT["q3_wdc_paths"][page] = entry


# ---------------------------------------------------------------------------
# Write
# ---------------------------------------------------------------------------
section("REPORT")
out = os.path.abspath("probe_report_01.json")
with open(out, "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)
print(f"  written: {out}")
print("  The number that matters most is Q2 n_overlap.")
