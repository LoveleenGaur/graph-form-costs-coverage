"""
RQ4 profile depth check.

Why this exists
---------------
build_07 reported 98 users with 2 or more sampled products, above the
threshold of 30 set in advance, so by the letter RQ4's user-level design
survives. That threshold counted users, not profile depth.

A user with exactly two reviews yields a profile of ONE review after holding
one out for evaluation. The median review in this harvest is 110 characters,
about twenty words. Attribute preferences cannot be inferred from that.

This is the same defect as grouping pass 1, which returned VIABLE while
counting container segments as categories. The rule measured the wrong
quantity. This script measures the right one before anything is built.

Criteria, fixed before running:
  - at least 30 users with 3 or more distinct sampled products, so that a
    leave-one-out design leaves at least 2 reviews in the profile
  - median profile text of at least 200 characters across those users

Both must hold for the user-level design. Otherwise RQ4 falls back to
item-level attribute salience, which needs reviews per product and not per
user, and which the harvest amply supports at 306 products.

Reads reviews_partial/ only. No downloads. Seconds to run.

Output: rq4_depth_check.json
"""

import json
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

PARTIAL = "reviews_partial"
MIN_USERS = 30
MIN_PRODUCTS_PER_USER = 3          # leaves >= 2 in the profile after holdout
MIN_MEDIAN_PROFILE_CHARS = 200

if not os.path.isdir(PARTIAL):
    sys.exit(f"{PARTIAL}/ not found. It is written by build_07_reviews.py.")

# user -> {product -> [review texts]}
user_products = defaultdict(lambda: defaultdict(list))
n_reviews = 0

for fn in sorted(os.listdir(PARTIAL)):
    if not fn.endswith(".json"):
        continue
    with open(os.path.join(PARTIAL, fn)) as fh:
        entry = json.load(fh)
    for asin, revs in entry.get("reviews", {}).items():
        for rv in revs:
            uid = rv.get("user_id")
            if not uid:
                continue
            user_products[uid][asin].append(rv.get("text") or "")
            n_reviews += 1

print("=" * 70)
print("RQ4 PROFILE DEPTH")
print("=" * 70)
print(f"  reviews considered : {n_reviews}")
print(f"  distinct users     : {len(user_products)}")

dist = Counter(len(p) for p in user_products.values())
print("\n  distinct sampled products per user:")
for k in sorted(dist):
    print(f"    {dist[k]:6d} users reviewed {k} product(s)")

qualifying = {u: p for u, p in user_products.items()
              if len(p) >= MIN_PRODUCTS_PER_USER}

# Profile text = everything except one held-out product, worst case the
# largest one held out. Measure the conservative figure.
profile_chars = []
for u, prods in qualifying.items():
    per_product = {a: sum(len(t) for t in texts) for a, texts in prods.items()}
    total = sum(per_product.values())
    worst = total - max(per_product.values())   # hold out the biggest
    profile_chars.append(worst)

profile_chars.sort()
median_chars = profile_chars[len(profile_chars) // 2] if profile_chars else 0

report = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "criteria": {
        "min_users": MIN_USERS,
        "min_products_per_user": MIN_PRODUCTS_PER_USER,
        "min_median_profile_chars": MIN_MEDIAN_PROFILE_CHARS,
        "rationale": (
            "build_07's threshold counted users with 2+ products, which leaves "
            "a one-review profile after holdout. These criteria measure "
            "profile depth instead."
        ),
    },
    "n_reviews": n_reviews,
    "n_users": len(user_products),
    "products_per_user_distribution": {str(k): v for k, v in sorted(dist.items())},
    "users_with_2plus": sum(v for k, v in dist.items() if k >= 2),
    "users_qualifying": len(qualifying),
    "median_profile_chars": median_chars,
    "profile_chars_quartiles": {
        "min": profile_chars[0] if profile_chars else 0,
        "q1": profile_chars[len(profile_chars)//4] if profile_chars else 0,
        "median": median_chars,
        "q3": profile_chars[3*len(profile_chars)//4] if profile_chars else 0,
        "max": profile_chars[-1] if profile_chars else 0,
    },
}

print(f"\n  users with >= {MIN_PRODUCTS_PER_USER} products: {len(qualifying)} "
      f"(need {MIN_USERS})")
print(f"  median profile text after worst-case holdout: {median_chars} chars "
      f"(need {MIN_MEDIAN_PROFILE_CHARS})")
if profile_chars:
    q = report["profile_chars_quartiles"]
    print(f"  profile chars  min {q['min']}  q1 {q['q1']}  "
          f"median {q['median']}  q3 {q['q3']}  max {q['max']}")

ok = len(qualifying) >= MIN_USERS and median_chars >= MIN_MEDIAN_PROFILE_CHARS
report["verdict"] = "USER_LEVEL_VIABLE" if ok else "FALL_BACK_TO_ITEM_LEVEL"

print("\n" + "=" * 70)
if ok:
    print("  USER-LEVEL RQ4 VIABLE on both criteria.")
    print("  Still an offline proxy with the post-purchase validity limit")
    print("  recorded in Protocol v1.2 section 10. Nothing here changes that.")
else:
    reasons = []
    if len(qualifying) < MIN_USERS:
        reasons.append(f"only {len(qualifying)} users with "
                       f"{MIN_PRODUCTS_PER_USER}+ products")
    if median_chars < MIN_MEDIAN_PROFILE_CHARS:
        reasons.append(f"median profile {median_chars} chars")
    report["reasons"] = reasons
    print("  FALL BACK TO ITEM-LEVEL ATTRIBUTE SALIENCE.")
    for r in reasons:
        print(f"    {r}")
    print("  The item-level analysis asks which attributes buyers mention for")
    print("  a product, needs reviews per product rather than per user, and is")
    print("  well supported: 306 of 400 products carry reviews.")
    print("  This requires an amendment to Protocol v1.2 section 10 recording")
    print("  that the user-level design was dropped and why.")
print("=" * 70)

with open("rq4_depth_check.json", "w") as fh:
    json.dump(report, fh, indent=2, default=str)
print("\n  written: rq4_depth_check.json")
