"""
Phase 1d: Deduplication diagnosis and personalization feasibility.

Two questions remain before the protocol can be frozen.

  Q4. ABO has 147,702 records but 145,615 unique item_ids. What distinguishes
      the duplicates? The answer determines the deduplication rule, which must
      be documented before sampling so that near-duplicates cannot leak across
      experimental conditions.

  Q5. 18,279 ABO items exist in the Amazon Reviews identifier space. But do
      enough users review enough of them to support user profiles? Presence of
      an ASIN is not the same as review density. If most linked items have one
      or two reviews and no user reviews several, the personalization layer
      has no basis regardless of the 12.55 percent join rate.

Assumes probe_01 and probe_02 already cached abo-listings.tar and
asin2category.json in /content/probe_work.

Runtime is dominated by Q5 streaming. MAX_LINES_PER_CATEGORY bounds it.
Raise it if the machine has time to spare; the extrapolation is reported
either way so the estimate stays honest.

Output: probe_report_03.json, linked_asins.json
"""

import gzip
import io
import json
import os
import tarfile
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

import requests

WORK = "/content/probe_work"
MAX_LINES_PER_CATEGORY = 4_000_000
MIN_PROFILE_ITEMS = 5  # reviews on linked items needed to call a user usable

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "config": {
        "max_lines_per_category": MAX_LINES_PER_CATEGORY,
        "min_profile_items": MIN_PROFILE_ITEMS,
    },
    "q4_duplicates": {},
    "q5_review_density": {},
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def first_value(v):
    if isinstance(v, list) and v:
        h = v[0]
        return h.get("value") if isinstance(h, dict) else str(h)
    if isinstance(v, str):
        return v
    return None


# ---------------------------------------------------------------------------
# Q4. What distinguishes duplicate item_ids?
# ---------------------------------------------------------------------------
section("Q4. DUPLICATE item_id DIAGNOSIS")

ABO_TAR = os.path.join(WORK, "abo-listings.tar")
by_id = defaultdict(list)

with tarfile.open(ABO_TAR) as tf:
    for shard in sorted(m for m in tf.getnames() if m.endswith(".json.gz")):
        raw = tf.extractfile(shard).read()
        with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8") as gz:
            for line in gz:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                iid = rec.get("item_id")
                if not iid:
                    continue
                by_id[str(iid)].append({
                    "country": rec.get("country"),
                    "marketplace": rec.get("marketplace"),
                    "domain_name": rec.get("domain_name"),
                    "product_type": first_value(rec.get("product_type")),
                    "main_image_id": rec.get("main_image_id"),
                    "n_bullets": len(rec.get("bullet_point") or []),
                    "name": first_value(rec.get("item_name")),
                })

dups = {k: v for k, v in by_id.items() if len(v) > 1}
REPORT["q4_duplicates"]["n_unique_ids"] = len(by_id)
REPORT["q4_duplicates"]["n_ids_with_duplicates"] = len(dups)
REPORT["q4_duplicates"]["n_extra_records"] = sum(len(v) - 1 for v in dups.values())
REPORT["q4_duplicates"]["multiplicity"] = dict(
    Counter(len(v) for v in dups.values()).most_common()
)

# Which field actually varies within a duplicate group?
varies = Counter()
for v in dups.values():
    for field in ("country", "marketplace", "domain_name", "product_type",
                  "main_image_id", "name"):
        if len({json.dumps(r[field], sort_keys=True) for r in v}) > 1:
            varies[field] += 1
REPORT["q4_duplicates"]["field_varies_within_group"] = dict(varies.most_common())

REPORT["q4_duplicates"]["examples"] = [
    {"item_id": k, "records": v} for k, v in list(dups.items())[:5]
]

print(f"  unique ids: {len(by_id)}")
print(f"  ids appearing more than once: {len(dups)}")
print(f"  extra records: {sum(len(v)-1 for v in dups.values())}")
print("\n  field varies within duplicate group (count of groups):")
for k, c in varies.most_common():
    print(f"    {c:6d}  {k}")
print("\n  example group:")
for k, v in list(dups.items())[:1]:
    print(f"    item_id {k}")
    for r in v:
        print(f"      {r['country']} / {r['domain_name']} / {r['product_type']} "
              f"/ bullets={r['n_bullets']} / img={r['main_image_id']}")

abo_ids = set(by_id.keys())
del by_id, dups


# ---------------------------------------------------------------------------
# Rebuild the linked subset from the cached asin2category.json
# ---------------------------------------------------------------------------
section("REBUILDING LINKED SUBSET")

a2c_path = None
for root, _, files in os.walk(WORK):
    for f in files:
        if f == "asin2category.json":
            a2c_path = os.path.join(root, f)
if not a2c_path:
    raise SystemExit("asin2category.json not found in %s; rerun probe_02" % WORK)

print(f"  loading {a2c_path}")
with open(a2c_path, "r", encoding="utf-8") as fh:
    a2c = json.load(fh)

linked = {i: a2c[i] for i in abo_ids if i in a2c}
del a2c

by_cat = Counter(linked.values())
REPORT["q5_review_density"]["n_linked"] = len(linked)
REPORT["q5_review_density"]["linked_by_category"] = dict(by_cat.most_common())

with open("linked_asins.json", "w") as fh:
    json.dump(linked, fh)
print(f"  linked items: {len(linked)} (saved to linked_asins.json)")


# ---------------------------------------------------------------------------
# Q5. Review density and usable users on the linked subset
# ---------------------------------------------------------------------------
section("Q5. REVIEW DENSITY ON LINKED SUBSET")

CATEGORY_TO_FILE = {
    "Grocery and Gourmet Food": "Grocery_and_Gourmet_Food",
    "Home and Kitchen": "Home_and_Kitchen",
    "Clothing Shoes and Jewelry": "Clothing_Shoes_and_Jewelry",
    "Tools and Home Improvement": "Tools_and_Home_Improvement",
    "Health and Household": "Health_and_Household",
}

linked_set = set(linked.keys())

for cat, stem in CATEGORY_TO_FILE.items():
    target = f"raw/review_categories/{stem}.jsonl"
    url = (
        "https://huggingface.co/datasets/McAuley-Lab/"
        f"Amazon-Reviews-2023/resolve/main/{target}"
    )
    entry = {"category": cat, "n_linked_items_in_category": by_cat.get(cat, 0)}
    print(f"\n  {stem}")
    t0 = time.time()
    try:
        item_hits = Counter()
        user_hits = Counter()
        n_lines = 0
        n_matched = 0
        text_lens = []

        with requests.get(url, stream=True, timeout=1800) as r:
            r.raise_for_status()
            for bline in r.iter_lines():
                n_lines += 1
                if n_lines > MAX_LINES_PER_CATEGORY:
                    break
                if not bline:
                    continue
                try:
                    rec = json.loads(bline.decode("utf-8", "replace"))
                except json.JSONDecodeError:
                    continue
                a = rec.get("asin")
                if a and a in linked_set:
                    n_matched += 1
                    item_hits[a] += 1
                    u = rec.get("user_id")
                    if u:
                        user_hits[u] += 1
                    t = rec.get("text") or ""
                    if len(text_lens) < 20000:
                        text_lens.append(len(t))

        elapsed = time.time() - t0
        usable = {u: c for u, c in user_hits.items() if c >= MIN_PROFILE_ITEMS}
        entry.update({
            "lines_scanned": n_lines,
            "truncated": n_lines > MAX_LINES_PER_CATEGORY,
            "reviews_on_linked_items": n_matched,
            "distinct_linked_items_with_reviews": len(item_hits),
            "coverage_of_linked_items_in_category": round(
                len(item_hits) / max(by_cat.get(cat, 1), 1), 4
            ),
            "median_reviews_per_matched_item": (
                sorted(item_hits.values())[len(item_hits) // 2] if item_hits else 0
            ),
            "distinct_users": len(user_hits),
            f"users_with_ge_{MIN_PROFILE_ITEMS}_linked_reviews": len(usable),
            "mean_review_text_chars": (
                round(sum(text_lens) / len(text_lens), 1) if text_lens else 0
            ),
            "elapsed_s": round(elapsed, 1),
        })
        print(f"    scanned {n_lines} lines in {elapsed:.0f}s"
              f"{' (TRUNCATED)' if entry['truncated'] else ''}")
        print(f"    reviews on linked items: {n_matched}")
        print(f"    linked items with >=1 review: {len(item_hits)} "
              f"of {by_cat.get(cat,0)} "
              f"({entry['coverage_of_linked_items_in_category']:.1%})")
        print(f"    distinct users: {len(user_hits)}, "
              f"with >={MIN_PROFILE_ITEMS} linked reviews: {len(usable)}")
        print(f"    mean review length: {entry['mean_review_text_chars']} chars")
    except Exception as exc:
        entry["error"] = f"{type(exc).__name__}: {exc}"
        print(f"    ERROR: {exc}")

    REPORT["q5_review_density"][stem] = entry


# ---------------------------------------------------------------------------
section("REPORT")
out = os.path.abspath("probe_report_03.json")
with open(out, "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)
print(f"  written: {out}")
print("\n  Decision rule for the personalization layer:")
print(f"    >= ~500 users with {MIN_PROFILE_ITEMS}+ linked reviews across")
print("    categories -> profile-based evaluation is viable")
print("    far fewer -> fall back to item-level attribute-salience evaluation")
print("    derived from review text, with no user profiles claimed")
