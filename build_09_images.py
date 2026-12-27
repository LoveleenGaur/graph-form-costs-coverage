"""
Phase 5a: Fetch the primary image for each sampled product.

Generation needs one image per product. They live in abo-images-small.tar
(3.25 GB), which is far too large to re-download every session, so the 400
images we actually need are extracted once and cached to Drive. Later runs
find them there and skip the download entirely.

Approach
--------
The archive contains images/metadata/images.csv.gz mapping image_id to a
relative path, plus the image files themselves. Tar is sequential and the
metadata may appear after some images, so the archive is downloaded in full
and then read twice rather than streamed once. 3.25 GB against roughly 70 GB
free disk in Colab.

Every extracted image is opened and verified, not merely written. A truncated
download that produces unreadable JPEGs would otherwise surface much later, in
the middle of a 3,600-generation run.

Inputs : sample_400.json
Outputs: images/ (local), Drive cache, image_manifest.json
"""

import gzip
import io
import json
import os
import shutil
import sys
import tarfile
import urllib.request
from collections import Counter
from datetime import datetime, timezone

ARCHIVE_URL = ("https://amazon-berkeley-objects.s3.amazonaws.com/"
               "archives/abo-images-small.tar")
WORK = "/content/probe_work"
LOCAL_DIR = "images"
DRIVE_DIR = "/content/drive/MyDrive/mpkg-paper/images"

REPORT = {"generated_utc": datetime.now(timezone.utc).isoformat()}


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} TB"


# ---------------------------------------------------------------------------
section("1. WHAT IS NEEDED")

if not os.path.exists("sample_400.json"):
    sys.exit("sample_400.json not found.")

with open("sample_400.json") as fh:
    sample = json.load(fh)

need = {}                      # image_id -> item_id
for iid, rec in sample.items():
    mid = rec.get("main_image_id")
    if mid:
        need[str(mid)] = iid

REPORT["products"] = len(sample)
REPORT["images_needed"] = len(need)
print(f"  products        : {len(sample)}")
print(f"  primary images  : {len(need)}")
missing_id = [i for i, r in sample.items() if not r.get("main_image_id")]
if missing_id:
    print(f"  WARNING {len(missing_id)} products have no main_image_id: "
          f"{missing_id[:5]}")
REPORT["products_without_image_id"] = missing_id


# ---------------------------------------------------------------------------
section("2. DRIVE CACHE")

os.makedirs(LOCAL_DIR, exist_ok=True)
drive_ok = os.path.isdir("/content/drive/MyDrive")
if drive_ok:
    os.makedirs(DRIVE_DIR, exist_ok=True)

restored = 0
if drive_ok:
    for image_id, item_id in need.items():
        src = os.path.join(DRIVE_DIR, f"{item_id}.jpg")
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(LOCAL_DIR, f"{item_id}.jpg"))
            restored += 1
    print(f"  restored from Drive cache: {restored} of {len(need)}")
else:
    print("  Drive not mounted; no cache, and results will not be cached")

have = {f[:-4] for f in os.listdir(LOCAL_DIR) if f.endswith(".jpg")}
outstanding = {k: v for k, v in need.items() if v not in have}
print(f"  still needed: {len(outstanding)}")

if not outstanding:
    print("  nothing to download")
else:
    # -----------------------------------------------------------------------
    section("3. DOWNLOAD ARCHIVE")

    os.makedirs(WORK, exist_ok=True)
    tar_path = os.path.join(WORK, "abo-images-small.tar")
    if os.path.exists(tar_path) and os.path.getsize(tar_path) > 3_000_000_000:
        print(f"  cached: {tar_path} ({human(os.path.getsize(tar_path))})")
    else:
        print(f"  downloading 3.25 GB, several minutes")

        def hook(blocks, bs, total):
            if total > 0 and blocks % 2000 == 0:
                done = blocks * bs
                print(f"    {human(done)} / {human(total)} "
                      f"({done/total:.0%})", flush=True)

        urllib.request.urlretrieve(ARCHIVE_URL, tar_path, reporthook=hook)
        print(f"  saved {human(os.path.getsize(tar_path))}")

    # -----------------------------------------------------------------------
    section("4. MAP IMAGE IDS TO PATHS")

    id_to_path = {}
    with tarfile.open(tar_path) as tf:
        meta = [m for m in tf.getnames()
                if m.endswith(".csv.gz") and "metadata" in m]
        if not meta:
            sys.exit("images metadata csv not found inside the archive")
        print(f"  metadata: {meta[0]}")
        raw = tf.extractfile(meta[0]).read()
        with gzip.open(io.BytesIO(raw), "rt", encoding="utf-8") as gz:
            header = gz.readline().strip().split(",")
            try:
                i_id = header.index("image_id")
                i_path = header.index("path")
            except ValueError:
                sys.exit(f"unexpected metadata header: {header}")
            for line in gz:
                parts = line.rstrip("\n").split(",")
                if len(parts) <= max(i_id, i_path):
                    continue
                if parts[i_id] in outstanding:
                    id_to_path[parts[i_id]] = parts[i_path]

    print(f"  resolved {len(id_to_path)} of {len(outstanding)} needed ids")
    unresolved = sorted(set(outstanding) - set(id_to_path))
    REPORT["unresolved_image_ids"] = unresolved[:20]
    REPORT["n_unresolved"] = len(unresolved)
    if unresolved:
        print(f"  UNRESOLVED {len(unresolved)}: {unresolved[:5]}")

    # -----------------------------------------------------------------------
    section("5. EXTRACT")

    want = {}                  # archive member suffix -> item_id
    for image_id, rel in id_to_path.items():
        want[rel] = outstanding[image_id]

    extracted = 0
    with tarfile.open(tar_path) as tf:
        for member in tf:
            if not member.isfile():
                continue
            for rel, item_id in want.items():
                if member.name.endswith(rel):
                    data = tf.extractfile(member).read()
                    with open(os.path.join(LOCAL_DIR, f"{item_id}.jpg"), "wb") as fh:
                        fh.write(data)
                    extracted += 1
                    break
            if extracted >= len(want):
                break
    print(f"  extracted {extracted}")


# ---------------------------------------------------------------------------
section("6. VERIFY")

from PIL import Image

ok, bad, sizes = 0, [], []
for item_id in sample:
    p = os.path.join(LOCAL_DIR, f"{item_id}.jpg")
    if not os.path.exists(p):
        bad.append((item_id, "absent"))
        continue
    try:
        with Image.open(p) as im:
            im.verify()
        with Image.open(p) as im:
            sizes.append(im.size)
        ok += 1
    except Exception as exc:
        bad.append((item_id, f"{type(exc).__name__}: {exc}"))

REPORT["verified_ok"] = ok
REPORT["failed"] = bad[:20]
REPORT["n_failed"] = len(bad)
if sizes:
    w = sorted(s[0] for s in sizes)
    h = sorted(s[1] for s in sizes)
    REPORT["dimensions"] = {
        "width_min": w[0], "width_median": w[len(w)//2], "width_max": w[-1],
        "height_min": h[0], "height_median": h[len(h)//2], "height_max": h[-1],
    }

print(f"  verified readable: {ok} of {len(sample)}")
if bad:
    print(f"  FAILED {len(bad)}:")
    for b in bad[:10]:
        print(f"    {b[0]}  {b[1]}")
if sizes:
    d = REPORT["dimensions"]
    print(f"  width  min {d['width_min']} median {d['width_median']} "
          f"max {d['width_max']}")
    print(f"  height min {d['height_min']} median {d['height_median']} "
          f"max {d['height_max']}")


# ---------------------------------------------------------------------------
section("7. CACHE TO DRIVE")

if drive_ok:
    copied = 0
    for f in os.listdir(LOCAL_DIR):
        if not f.endswith(".jpg"):
            continue
        dst = os.path.join(DRIVE_DIR, f)
        if not os.path.exists(dst):
            shutil.copy2(os.path.join(LOCAL_DIR, f), dst)
            copied += 1
    total = sum(os.path.getsize(os.path.join(DRIVE_DIR, f))
                for f in os.listdir(DRIVE_DIR) if f.endswith(".jpg"))
    print(f"  copied {copied} new, cache now "
          f"{len(os.listdir(DRIVE_DIR))} files, {human(total)}")
    print("  Later sessions restore from here; the 3.25 GB archive is not")
    print("  needed again.")
else:
    print("  Drive not mounted; images exist only in this runtime")

with open("image_manifest.json", "w") as fh:
    json.dump(REPORT, fh, indent=2, default=str)
print("\n  written: image_manifest.json")

if len(bad) > 0:
    print(f"\n  {len(bad)} products lack a usable image. Generation cannot")
    print("  include them. If the count is small they are reported as an")
    print("  exclusion; if large, investigate before running generation.")
