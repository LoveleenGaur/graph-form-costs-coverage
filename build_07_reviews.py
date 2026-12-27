"""
Phase 4d: Attach customer reviews to the sampled products.

Closes CQ16 and CQ17 and supplies the input for RQ4 (exploratory).

What this does
--------------
For each of the 400 sampled ASINs, streams the Amazon Reviews 2023 category
file it belongs to and collects reviews whose `asin` matches. Reviews are
attached as sdo:Review with body, rating, author and date.

Design decisions, stated rather than assumed
--------------------------------------------
1. Category-to-filename mapping is DISCOVERED from the Hugging Face repo
   listing, not constructed by string substitution. A category with no
   matching file is reported, not silently skipped.

2. `user_id` is kept as published. Hashing with a published salt gives no
   protection; hashing with an unpublished one breaks the reproducibility of
   the RQ4 user grouping. These identifiers are already public in a
   CC-licensed dataset.

3. Reviews per product are capped (MAX_REVIEWS_PER_PRODUCT). A handful of
   products would otherwise contribute tens of thousands of reviews and
   dominate CQ17.

4. Lines scanned per file are capped (MAX_LINES_PER_FILE). Truncation is
   REPORTED per category, because a product with no reviews after a truncated
   scan is not the same as a product with no reviews.

5. Checkpointing. Each category's harvest is written to reviews_partial/
   before moving on, so a disconnected runtime resumes instead of restarting.
   Delete that directory to force a clean re-run.

Inputs : sample_400.json, linked_asins.json, mpkg-kg.ttl
Outputs: mpkg-kg.ttl (updated), mpkg-kg-noreviews.ttl (backup),
         review_population_report.json, reviews_partial/
"""

import json
import os
import shutil
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

import requests
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, XSD

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
D = Namespace("https://w3id.org/mpkg/data/")

MAX_LINES_PER_FILE = 6_000_000
MAX_REVIEWS_PER_PRODUCT = 20
PARTIAL_DIR = "reviews_partial"
REPO = "McAuley-Lab/Amazon-Reviews-2023"

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "config": {
        "max_lines_per_file": MAX_LINES_PER_FILE,
        "max_reviews_per_product": MAX_REVIEWS_PER_PRODUCT,
        "user_id_policy": "kept as published; see script docstring",
    },
    "categories": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


# ---------------------------------------------------------------------------
# 1. Which products, in which categories
# ---------------------------------------------------------------------------
section("1. TARGETS")

for f in ("sample_400.json", "linked_asins.json", "mpkg-kg.ttl"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")

with open("sample_400.json") as fh:
    sample = json.load(fh)
with open("linked_asins.json") as fh:
    linked = json.load(fh)

by_category = defaultdict(set)
for iid in sample:
    cat = linked.get(iid)
    if cat:
        by_category[cat].add(iid)

print(f"  {len(sample)} products across {len(by_category)} categories")
for c, ids in sorted(by_category.items(), key=lambda kv: -len(kv[1])):
    print(f"    {len(ids):4d}  {c}")

REPORT["n_products"] = len(sample)
REPORT["products_per_category"] = {c: len(v) for c, v in by_category.items()}


# ---------------------------------------------------------------------------
# 2. Discover the review file for each category
# ---------------------------------------------------------------------------
section("2. RESOLVE CATEGORY FILES")

from huggingface_hub import HfApi

api = HfApi()
info = api.dataset_info(REPO)
available = [s.rfilename for s in (info.siblings or [])]
review_files = [f for f in available if f.startswith("raw/review_categories/")]
print(f"  {len(review_files)} review category files in the repo")

# Match by normalised stem rather than by constructing a filename.
def norm(s):
    return "".join(ch.lower() for ch in s if ch.isalnum())


stem_to_file = {norm(os.path.basename(f).replace(".jsonl", "")): f
                for f in review_files}

resolved, unresolved = {}, []
for cat in by_category:
    f = stem_to_file.get(norm(cat))
    if f:
        resolved[cat] = f
    else:
        unresolved.append(cat)

print(f"  resolved  : {len(resolved)}")
for c in unresolved:
    print(f"  UNRESOLVED: {c} ({len(by_category[c])} products) -- no review file")
REPORT["unresolved_categories"] = {c: len(by_category[c]) for c in unresolved}


# ---------------------------------------------------------------------------
# 3. Harvest, with checkpointing
# ---------------------------------------------------------------------------
section("3. HARVEST")

os.makedirs(PARTIAL_DIR, exist_ok=True)
harvest = {}

for cat, path in sorted(resolved.items(), key=lambda kv: -len(by_category[kv[0]])):
    ckpt = os.path.join(PARTIAL_DIR, norm(cat) + ".json")
    if os.path.exists(ckpt):
        with open(ckpt) as fh:
            entry = json.load(fh)
        harvest[cat] = entry
        print(f"  {cat}: resumed from checkpoint "
              f"({sum(len(v) for v in entry['reviews'].values())} reviews)")
        REPORT["categories"][cat] = entry["stats"]
        continue

    targets = by_category[cat]
    url = f"https://huggingface.co/datasets/{REPO}/resolve/main/{path}"
    print(f"\n  {cat}: {len(targets)} products, streaming {path}")
    t0 = time.time()
    reviews = defaultdict(list)
    n_lines = 0
    truncated = False

    try:
        with requests.get(url, stream=True, timeout=2400) as r:
            r.raise_for_status()
            for bline in r.iter_lines():
                n_lines += 1
                if n_lines > MAX_LINES_PER_FILE:
                    truncated = True
                    break
                if not bline:
                    continue
                try:
                    rec = json.loads(bline.decode("utf-8", "replace"))
                except json.JSONDecodeError:
                    continue
                a = rec.get("asin")
                if a in targets and len(reviews[a]) < MAX_REVIEWS_PER_PRODUCT:
                    reviews[a].append({
                        "text": (rec.get("text") or "")[:4000],
                        "title": rec.get("title") or "",
                        "rating": rec.get("rating"),
                        "user_id": rec.get("user_id"),
                        "timestamp": rec.get("timestamp"),
                        "verified": rec.get("verified_purchase"),
                    })
    except Exception as exc:
        print(f"    ERROR: {exc}")
        REPORT["categories"][cat] = {"error": f"{type(exc).__name__}: {exc}"}
        continue

    elapsed = time.time() - t0
    n_rev = sum(len(v) for v in reviews.values())
    stats = {
        "file": path,
        "products_targeted": len(targets),
        "products_with_reviews": len(reviews),
        "product_coverage": round(len(reviews) / len(targets), 4),
        "reviews_collected": n_rev,
        "lines_scanned": n_lines,
        "truncated": truncated,
        "elapsed_s": round(elapsed, 1),
    }
    entry = {"reviews": {k: v for k, v in reviews.items()}, "stats": stats}
    with open(ckpt, "w") as fh:
        json.dump(entry, fh)
    harvest[cat] = entry
    REPORT["categories"][cat] = stats

    print(f"    {n_rev} reviews for {len(reviews)}/{len(targets)} products "
          f"({len(reviews)/len(targets):.0%}) in {elapsed:.0f}s"
          f"{' TRUNCATED' if truncated else ''}")


# ---------------------------------------------------------------------------
# 4. Attach to the graph
# ---------------------------------------------------------------------------
section("4. ATTACH TO GRAPH")

shutil.copy2("mpkg-kg.ttl", "mpkg-kg-noreviews.ttl")
print("  backup: mpkg-kg-noreviews.ttl")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")
before = len(g)
for p, n in (("mpkg", MPKG), ("sdo", SDO), ("d", D)):
    g.bind(p, n)

n_reviews = 0
products_with = set()
text_lengths = []

for cat, entry in harvest.items():
    for iid, revs in entry["reviews"].items():
        prod = D[f"product/{iid}"]
        if (prod, RDF.type, MPKG.Product) not in g:
            continue
        for i, rv in enumerate(revs):
            r = D[f"review/{iid}/{i}"]
            g.add((r, RDF.type, SDO.Review))
            body = (rv.get("text") or "").strip()
            if body:
                g.add((r, SDO.reviewBody, Literal(body)))
                text_lengths.append(len(body))
            if rv.get("title"):
                g.add((r, SDO.name, Literal(rv["title"])))
            if rv.get("rating") is not None:
                g.add((r, SDO.reviewRating,
                       Literal(rv["rating"], datatype=XSD.decimal)))
            if rv.get("user_id"):
                g.add((r, SDO.author, D[f"user/{rv['user_id']}"]))
            g.add((prod, SDO.review, r))
            n_reviews += 1
            products_with.add(iid)

REPORT["attached"] = {
    "reviews": n_reviews,
    "products_with_reviews": len(products_with),
    "product_coverage": round(len(products_with) / len(sample), 4),
    "mean_review_chars": round(sum(text_lengths) / len(text_lengths), 1)
    if text_lengths else 0,
    "median_review_chars": sorted(text_lengths)[len(text_lengths) // 2]
    if text_lengths else 0,
    "triples_added": len(g) - before,
}
print(f"  reviews attached      : {n_reviews}")
print(f"  products with reviews : {len(products_with)} of {len(sample)} "
      f"({len(products_with)/len(sample):.1%})")
if text_lengths:
    print(f"  mean review length    : "
          f"{sum(text_lengths)/len(text_lengths):.0f} chars")
    print(f"  median review length  : "
          f"{sorted(text_lengths)[len(text_lengths)//2]} chars")

g.serialize("mpkg-kg.ttl", format="turtle")
print(f"  mpkg-kg.ttl: {len(g)} triples (was {before})")


# ---------------------------------------------------------------------------
# 5. RQ4 feasibility, measured rather than assumed
# ---------------------------------------------------------------------------
section("5. RQ4 FEASIBILITY")

users = Counter()
for cat, entry in harvest.items():
    for iid, revs in entry["reviews"].items():
        for rv in revs:
            if rv.get("user_id"):
                users[rv["user_id"]] += 1

multi = {u: c for u, c in users.items() if c >= 2}
REPORT["rq4"] = {
    "distinct_users": len(users),
    "users_with_2plus_sampled_products": len(multi),
    "note": (
        "RQ4 profiles need a user who reviewed more than one sampled product. "
        "With 400 products drawn from 9,345 eligible, that overlap is expected "
        "to be small. Measured here rather than assumed."
    ),
}
print(f"  distinct users                    : {len(users)}")
print(f"  users with 2+ sampled products    : {len(multi)}")
if len(multi) < 30:
    print("\n  Too few for user-level profiling. RQ4 falls back to the")
    print("  item-level attribute-salience analysis described in Protocol")
    print("  v1.2 section 10, which needs reviews per product, not per user.")
    REPORT["rq4"]["action"] = "fall back to item-level attribute salience"

with open("review_population_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, ensure_ascii=False, default=str)
print("\n  written: review_population_report.json")
print("  Next: rerun build_04_competency_queries.py for CQ16 and CQ17.")
