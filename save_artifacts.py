"""
Save every project artifact out of the Colab runtime.

Colab runtimes are ephemeral. Several artifacts here are expensive or
impossible to reproduce casually:

  linked_asins.json   required a 1.25 GB download of asin2category.json
  mpkg-kg.ttl         the populated graph, 42,753 triples
  sample_400.json     the frozen sample (reproducible from seed 20260829,
                      but only if abo-listings.tar is re-downloaded)
  the reports         the evidence base for every number in the manuscript

This copies everything found into Google Drive and writes a manifest with
SHA-256 checksums, so a later session can verify nothing was corrupted in
transit. If Drive is not mounted it falls back to a zip in /content that you
can download from the file browser.

Usage in Colab:

    from google.colab import drive
    drive.mount('/content/drive')
    exec(open('save_artifacts.py').read())

Safe to run repeatedly. Existing files are overwritten only when the source
differs, and every action is reported.
"""

import hashlib
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone

DRIVE_DIR = "/content/drive/MyDrive/mpkg-paper"
FALLBACK_ZIP = "/content/mpkg-paper-artifacts.zip"

# Grouped so the manifest shows what each file is for.
ARTIFACTS = {
    "protocol": [
        "PROTOCOL_v1.md",
        "PROTOCOL_v1.1.md",
        "PROTOCOL_v1.2.md",
        "COMPETENCY_QUESTIONS_v1.md",
    ],
    "ontology": [
        "mpkg-ontology.ttl",
        "mpkg-ontology.owl",
        "mpkg-reasoning-bundle.owl",
        "mpkg-ontology-for-oops.rdf",
        "term_reuse_report.json",
        "term_reuse_table.md",
        "ontology_build_report.json",
        "reasoning_repair_report.json",
        "integrity_report.json",
        "oops_response.rdf",
    ],
    "data_expensive": [
        "linked_asins.json",
        "frame_eligible.json",
        "sample_400.json",
        "mpkg-kg.ttl",
    ],
    "reports": [
        "probe_report.json",
        "probe_report_01.json",
        "probe_report_02.json",
        "probe_report_03.json",
        "field_structures.json",
        "sampling_report.json",
        "stratum_table.md",
        "grouping_check.json",
        "grouping_check_v2.json",
        "grouping_check_v3.json",
        "population_report.json",
        "coverage_audit.json",
        "cq_coverage_report.json",
    ],
    "scripts": [
        "probe_00_data_availability.py",
        "probe_01_schema_and_linkage.py",
        "probe_02_full_corpus_and_linkage.py",
        "probe_03_dedup_and_density.py",
        "probe_04_vocabulary_terms.py",
        "build_01_ontology.py",
        "build_02_evaluate_ontology.py",
        "build_03_reasoning_repair.py",
        "build_04_competency_queries.py",
        "build_05_sample.py",
        "build_06_populate.py",
        "verify_integrity.py",
        "audit_coverage.py",
        "inspect_sample_fields.py",
        "check_analysis_grouping.py",
        "check_analysis_grouping_v2.py",
        "check_analysis_grouping_v3.py",
        "save_artifacts.py",
    ],
}


def sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def human(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


print("=" * 70)
print("ARTIFACT SAVE")
print("=" * 70)

drive_ok = os.path.isdir("/content/drive/MyDrive")
target = DRIVE_DIR if drive_ok else None
if drive_ok:
    os.makedirs(target, exist_ok=True)
    print(f"  Drive mounted. Target: {target}")
else:
    print("  Drive NOT mounted. Falling back to a zip archive.")
    print("  To use Drive instead:")
    print("      from google.colab import drive")
    print("      drive.mount('/content/drive')")

manifest = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "target": target or FALLBACK_ZIP,
    "groups": {},
}

found, missing, total_bytes = [], [], 0

for group, files in ARTIFACTS.items():
    entries = {}
    print(f"\n  [{group}]")
    for f in files:
        if not os.path.exists(f):
            missing.append(f)
            print(f"    --  {f}")
            continue
        size = os.path.getsize(f)
        digest = sha256(f)
        entries[f] = {"bytes": size, "sha256": digest}
        found.append(f)
        total_bytes += size
        print(f"    OK  {f:44s} {human(size):>10s}")
    manifest["groups"][group] = entries

manifest["n_found"] = len(found)
manifest["n_missing"] = len(missing)
manifest["missing"] = missing
manifest["total_bytes"] = total_bytes

print(f"\n  found {len(found)} artifacts, {human(total_bytes)}")
if missing:
    print(f"  {len(missing)} not present in this runtime:")
    for m in missing:
        print(f"    {m}")
    print("  (Some are expected to be absent if that step has not run yet.)")

# --- copy or zip -------------------------------------------------------
if drive_ok:
    copied = skipped = 0
    for f in found:
        dest = os.path.join(target, f)
        if os.path.exists(dest) and sha256(dest) == sha256(f):
            skipped += 1
            continue
        shutil.copy2(f, dest)
        copied += 1
    with open(os.path.join(target, "MANIFEST.json"), "w") as fh:
        json.dump(manifest, fh, indent=2)
    print(f"\n  copied {copied}, unchanged {skipped}")
    print(f"  manifest: {os.path.join(target, 'MANIFEST.json')}")
else:
    with zipfile.ZipFile(FALLBACK_ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for f in found:
            z.write(f)
        z.writestr("MANIFEST.json", json.dumps(manifest, indent=2))
    print(f"\n  written: {FALLBACK_ZIP} ({human(os.path.getsize(FALLBACK_ZIP))})")
    print("  Download it from the Colab file browser before the runtime ends.")

# --- what would cost the most to lose ----------------------------------
print("\n" + "=" * 70)
print("IF YOU SAVE NOTHING ELSE, SAVE THESE")
print("=" * 70)
for f, why in (
    ("linked_asins.json", "needs a 1.25 GB re-download to rebuild"),
    ("mpkg-kg.ttl", "the populated graph; everything downstream reads it"),
    ("sample_400.json", "the frozen sample; reproducible only with the tar"),
    ("mpkg-ontology.ttl", "the ontology artifact itself"),
    ("coverage_audit.json", "the corrected coverage figures for the paper"),
):
    mark = "OK " if os.path.exists(f) else "!! "
    print(f"  {mark} {f:24s} {why}")

print("\n  Note: abo-listings.tar (87 MB) and asin2category.json (1.25 GB) are")
print("  NOT saved. They are re-downloadable and would bloat Drive. Only the")
print("  derived artifacts are kept.")
