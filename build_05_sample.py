"""
Phase 4a: Deduplication and the frozen stratified sample.

Implements Protocol v1.0 sections 4 and 5 exactly. Nothing here is decided at
runtime; every rule was fixed before any result existed.

  Section 4  deduplication. 1,932 item_ids occur more than once, differing on
             domain_name (all 1,932 groups), country (1,859), item_name (1,765)
             and main_image_id (694). Because the image differs in 694 groups,
             locale variants are not visually identical and would leak
             near-duplicates across experimental conditions.

  Section 5  sampling. ABO is 43.91 percent CELLULAR_PHONE_CASE corpus-wide and
             uniformly so across all 16 shards, therefore stratification is by
             product_type, not by shard. n = 400, no product_type above 15
             percent (60 items), types with fewer than 5 eligible items
             excluded, seed 20260829.

Inputs
------
  abo-listings.tar   downloaded if absent
  linked_asins.json  from probe_03; the 18,279-item frame

Outputs
-------
  sample_400.json      the frozen sample, one record per product
  frame_eligible.json  the full eligible frame the sample was drawn from
  sampling_report.json counts at every step
  stratum_table.md     realised stratum distribution for the manuscript
"""

import gzip
import io
import json
import os
import random
import tarfile
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone

SEED = 20260829
TARGET_N = 400
MAX_STRATUM_SHARE = 0.15          # Protocol 5.3
MIN_ELIGIBLE_PER_TYPE = 5         # Protocol 5.3
WORK = "/content/probe_work"
ABO_URL = ("https://amazon-berkeley-objects.s3.amazonaws.com/"
           "archives/abo-listings.tar")

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "seed": SEED,
    "target_n": TARGET_N,
    "max_stratum_share": MAX_STRATUM_SHARE,
    "min_eligible_per_type": MIN_ELIGIBLE_PER_TYPE,
}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def values(field, lang_prefix=None):
    """ABO fields are lists of {language_tag, value}. Return matching values."""
    if not field:
        return []
    if isinstance(field, str):
        return [field]
    out = []
    for item in field:
        if isinstance(item, dict):
            if lang_prefix and not str(item.get("language_tag", "")).startswith(lang_prefix):
                continue
            if "value" in item:
                out.append(item["value"])
        else:
            out.append(str(item))
    return out


def first(field):
    v = values(field)
    return v[0] if v else None


# ---------------------------------------------------------------------------
# 1. Load ABO
# ---------------------------------------------------------------------------
section("1. LOAD ABO")

os.makedirs(WORK, exist_ok=True)
tar_path = os.path.join(WORK, "abo-listings.tar")
if not os.path.exists(tar_path):
    print("  downloading abo-listings.tar")
    urllib.request.urlretrieve(ABO_URL, tar_path)

records = []
with tarfile.open(tar_path) as tf:
    for shard in sorted(m for m in tf.getnames() if m.endswith(".json.gz")):
        raw = tf.extractfile(shard).read()
        with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8") as gz:
            for line in gz:
                line = line.strip()
                if line:
                    records.append(json.loads(line))

REPORT["abo_records_loaded"] = len(records)
print(f"  {len(records)} records")


# ---------------------------------------------------------------------------
# 2. Deduplication (Protocol section 4)
# ---------------------------------------------------------------------------
section("2. DEDUPLICATION")

by_id = defaultdict(list)
for r in records:
    iid = r.get("item_id")
    if iid:
        by_id[str(iid)].append(r)

rule_counts = Counter()


def pick(group):
    """Protocol 4, applied in order. Returns (kept, reason)."""
    if len(group) == 1:
        return group[0], "unique"

    us_com = [r for r in group
              if r.get("country") == "US" and r.get("domain_name") == "amazon.com"]
    if us_com:
        return sorted(us_com, key=lambda r: str(r.get("domain_name")))[0], "rule1_us_amazon_com"

    us_any = [r for r in group if r.get("country") == "US"]
    if us_any:
        return sorted(us_any, key=lambda r: str(r.get("domain_name")))[0], "rule2_us_any_domain"

    best = max(group, key=lambda r: len(values(r.get("bullet_point"), "en_US")))
    if len(values(best.get("bullet_point"), "en_US")) > 0:
        return best, "rule3_most_en_US_bullets"

    return sorted(group, key=lambda r: str(r.get("domain_name")))[0], "rule4_first_domain"


deduped = {}
discarded_total = 0
for iid, group in by_id.items():
    kept, reason = pick(group)
    deduped[iid] = kept
    rule_counts[reason] += 1
    discarded_total += len(group) - 1

REPORT["dedup"] = {
    "unique_item_ids": len(by_id),
    "records_discarded": discarded_total,
    "rule_applied_counts": dict(rule_counts.most_common()),
}
print(f"  unique item_ids : {len(by_id)}")
print(f"  records discarded: {discarded_total}")
for k, v in rule_counts.most_common():
    print(f"    {v:7d}  {k}")


# ---------------------------------------------------------------------------
# 3. Frame and eligibility (Protocol section 5.2, 5.3)
# ---------------------------------------------------------------------------
section("3. FRAME AND ELIGIBILITY")

if not os.path.exists("linked_asins.json"):
    raise SystemExit(
        "linked_asins.json not found. It is produced by probe_03 and requires "
        "asin2category.json (1.25 GB). Restore it before sampling."
    )
with open("linked_asins.json") as fh:
    linked = json.load(fh)
linked_ids = set(linked.keys())
print(f"  linked frame: {len(linked_ids)} item_ids")

frame = {i: deduped[i] for i in linked_ids if i in deduped}
print(f"  present after deduplication: {len(frame)}")


def eligible(r):
    """Protocol 5.3: resolvable primary image and at least one en_US bullet."""
    if not r.get("main_image_id"):
        return False, "no_main_image_id"
    if not values(r.get("bullet_point"), "en_US"):
        return False, "no_en_US_bullet_point"
    return True, None


elig, reasons = {}, Counter()
for iid, r in frame.items():
    ok, why = eligible(r)
    if ok:
        elig[iid] = r
    else:
        reasons[why] += 1

REPORT["frame"] = {
    "linked_ids": len(linked_ids),
    "in_deduped_abo": len(frame),
    "eligible": len(elig),
    "excluded_reasons": dict(reasons.most_common()),
}
print(f"  eligible: {len(elig)}")
for k, v in reasons.most_common():
    print(f"    excluded {v:6d}  {k}")


# ---------------------------------------------------------------------------
# 4. Strata
# ---------------------------------------------------------------------------
section("4. STRATA")

by_type = defaultdict(list)
for iid, r in elig.items():
    pt = first(r.get("product_type"))
    if pt:
        by_type[pt].append(iid)

small = {t: len(v) for t, v in by_type.items() if len(v) < MIN_ELIGIBLE_PER_TYPE}
for t in small:
    del by_type[t]

REPORT["strata"] = {
    "types_eligible": len(by_type) + len(small),
    "types_excluded_too_small": len(small),
    "items_lost_to_small_types": sum(small.values()),
    "types_retained": len(by_type),
    "items_available": sum(len(v) for v in by_type.values()),
}
print(f"  product types with >= {MIN_ELIGIBLE_PER_TYPE} eligible items: {len(by_type)}")
print(f"  types excluded as too small: {len(small)} "
      f"({sum(small.values())} items)")
print(f"  items available: {sum(len(v) for v in by_type.values())}")
print("\n  ten largest strata:")
for t, v in sorted(by_type.items(), key=lambda kv: -len(kv[1]))[:10]:
    print(f"    {len(v):6d}  {t}")


# ---------------------------------------------------------------------------
# 5. Allocation: proportional, capped, with iterative redistribution
# ---------------------------------------------------------------------------
section("5. ALLOCATION")

cap = int(TARGET_N * MAX_STRATUM_SHARE)
print(f"  cap per stratum: {cap} ({MAX_STRATUM_SHARE:.0%} of {TARGET_N})")

available = {t: len(v) for t, v in by_type.items()}
alloc = {t: 0 for t in by_type}
remaining = TARGET_N
open_strata = set(by_type)

# Each round distributes what is left proportionally to remaining capacity,
# then closes any stratum that hit its cap or exhausted its items. Repeats
# until the target is met or no capacity remains.
for _ in range(50):
    if remaining <= 0 or not open_strata:
        break
    pool = sum(min(available[t], cap) - alloc[t] for t in open_strata)
    if pool <= 0:
        break
    added = 0
    for t in sorted(open_strata):
        room = min(available[t], cap) - alloc[t]
        if room <= 0:
            continue
        take = min(room, max(1, round(remaining * room / pool)))
        take = min(take, remaining - added)
        if take <= 0:
            continue
        alloc[t] += take
        added += take
        if added >= remaining:
            break
    remaining -= added
    open_strata = {t for t in open_strata
                   if alloc[t] < min(available[t], cap)}
    if added == 0:
        break

total_alloc = sum(alloc.values())
REPORT["allocation"] = {
    "cap_per_stratum": cap,
    "strata_allocated": sum(1 for v in alloc.values() if v > 0),
    "total_allocated": total_alloc,
    "shortfall": TARGET_N - total_alloc,
}
print(f"  strata receiving items: {sum(1 for v in alloc.values() if v > 0)}")
print(f"  total allocated: {total_alloc} of {TARGET_N}")
if total_alloc < TARGET_N:
    print(f"  SHORTFALL {TARGET_N - total_alloc}: capacity exhausted under the cap.")
    print("  Reported as-is. The cap is not relaxed to reach the target.")


# ---------------------------------------------------------------------------
# 6. Draw
# ---------------------------------------------------------------------------
section("6. DRAW")

rng = random.Random(SEED)
sample_ids = []
for t in sorted(alloc):
    n = alloc[t]
    if n <= 0:
        continue
    pool = sorted(by_type[t])          # sort first so the draw is reproducible
    sample_ids.extend(rng.sample(pool, n))

sample_ids = sorted(set(sample_ids))
REPORT["sample"] = {"n": len(sample_ids)}
print(f"  drawn: {len(sample_ids)} products")

realised = Counter(first(elig[i].get("product_type")) for i in sample_ids)
top_share = realised.most_common(1)[0][1] / len(sample_ids) if sample_ids else 0
REPORT["sample"]["n_strata"] = len(realised)
REPORT["sample"]["top_stratum"] = realised.most_common(1)[0][0] if realised else None
REPORT["sample"]["top_stratum_share"] = round(top_share, 4)
REPORT["sample"]["realised_distribution"] = dict(realised.most_common())

print(f"  strata represented: {len(realised)}")
print(f"  largest stratum share: {top_share:.1%} "
      f"(cap {MAX_STRATUM_SHARE:.0%})")
assert top_share <= MAX_STRATUM_SHARE + 1e-9, "cap violated"

# ABO's corpus-wide dominant category, for contrast in the manuscript.
phone = realised.get("CELLULAR_PHONE_CASE", 0)
REPORT["sample"]["cellular_phone_case_share"] = round(phone / max(len(sample_ids), 1), 4)
print(f"  CELLULAR_PHONE_CASE in sample: {phone} "
      f"({phone/max(len(sample_ids),1):.1%}); corpus-wide it is 43.91%")


# ---------------------------------------------------------------------------
# 7. Write
# ---------------------------------------------------------------------------
section("7. WRITE")

with open("sample_400.json", "w") as fh:
    json.dump({i: elig[i] for i in sample_ids}, fh, indent=1)
with open("frame_eligible.json", "w") as fh:
    json.dump(sorted(elig.keys()), fh)
with open("sampling_report.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)

lines = ["# Realised stratum distribution", "",
         f"Seed {SEED}. Target n = {TARGET_N}. "
         f"Cap {MAX_STRATUM_SHARE:.0%} per product type.", "",
         "| Product type | Eligible in frame | Sampled | Share |",
         "|---|---|---|---|"]
for t, n in realised.most_common():
    lines.append(f"| {t} | {len(by_type.get(t, []))} | {n} | "
                 f"{n/len(sample_ids):.1%} |")
lines += ["", f"**Total** | | {len(sample_ids)} | 100% |"]
with open("stratum_table.md", "w") as fh:
    fh.write("\n".join(lines) + "\n")

for f in ("sample_400.json", "frame_eligible.json",
          "sampling_report.json", "stratum_table.md"):
    print(f"  written: {f}")
