"""
Phase 1: Data and environment availability probe.

Purpose
-------
Nothing in the study design should be assumed. This script verifies, on the
machine that will actually run the experiments, which datasets are reachable,
which packages install, and what compute is available. It asserts nothing about
the datasets themselves; it only reports what responds.

Run in Google Colab:
    !pip -q install requests
    exec(open('probe_00_data_availability.py').read())

Output
------
probe_report.json in the working directory. Send that file back before we
freeze the protocol.

Note on URLs: the candidate endpoints below are unverified starting points.
The script reports which of them resolve. Do not treat any URL in this file as
confirmed until the report says so.
"""

import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone

REPORT = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "environment": {},
    "packages": {},
    "endpoints": {},
    "huggingface": {},
    "java_reasoner": {},
}


def section(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


# ---------------------------------------------------------------------------
# 1. Environment
# ---------------------------------------------------------------------------
section("1. ENVIRONMENT")

REPORT["environment"]["python"] = sys.version.split()[0]
REPORT["environment"]["platform"] = platform.platform()

try:
    total, used, free = shutil.disk_usage("/")
    REPORT["environment"]["disk_free_gb"] = round(free / 1e9, 1)
except Exception as exc:
    REPORT["environment"]["disk_free_gb"] = f"error: {exc}"

try:
    with open("/proc/meminfo") as fh:
        for line in fh:
            if line.startswith("MemTotal"):
                REPORT["environment"]["ram_gb"] = round(
                    int(line.split()[1]) / 1e6, 1
                )
                break
except Exception as exc:
    REPORT["environment"]["ram_gb"] = f"error: {exc}"

try:
    import torch

    REPORT["environment"]["torch"] = torch.__version__
    REPORT["environment"]["cuda_available"] = torch.cuda.is_available()
    if torch.cuda.is_available():
        REPORT["environment"]["gpu_name"] = torch.cuda.get_device_name(0)
        REPORT["environment"]["gpu_vram_gb"] = round(
            torch.cuda.get_device_properties(0).total_memory / 1e9, 1
        )
except ImportError:
    REPORT["environment"]["torch"] = "not installed"

for k, v in REPORT["environment"].items():
    print(f"  {k}: {v}")


# ---------------------------------------------------------------------------
# 2. Packages required by the study
# ---------------------------------------------------------------------------
section("2. PACKAGES")

# import_name -> what it is needed for
NEEDED = {
    "rdflib": "RDF graph construction and SPARQL",
    "owlready2": "OWL ontology authoring and reasoning",
    "pandas": "tabular handling",
    "numpy": "numerics",
    "scipy": "statistical tests",
    "statsmodels": "multiple-comparison correction",
    "transformers": "vision-language models",
    "datasets": "Hugging Face dataset loading",
    "sentence_transformers": "embedding baselines for entity matching",
    "PIL": "image loading",
    "requests": "endpoint probing",
}

for mod, why in NEEDED.items():
    try:
        m = __import__(mod)
        ver = getattr(m, "__version__", "unknown")
        REPORT["packages"][mod] = {"installed": True, "version": str(ver), "for": why}
        print(f"  OK      {mod:24s} {ver}")
    except ImportError:
        REPORT["packages"][mod] = {"installed": False, "for": why}
        print(f"  MISSING {mod:24s} ({why})")


# ---------------------------------------------------------------------------
# 3. Dataset endpoints
# ---------------------------------------------------------------------------
section("3. DATASET ENDPOINTS (candidates, unverified)")

CANDIDATES = {
    "ABO_index": "https://amazon-berkeley-objects.s3.amazonaws.com/index.html",
    "ABO_listings_tar": "https://amazon-berkeley-objects.s3.amazonaws.com/archives/abo-listings.tar",
    "ABO_images_small_tar": "https://amazon-berkeley-objects.s3.amazonaws.com/archives/abo-images-small.tar",
    "WDC_products_home": "https://webdatacommons.org/largescaleproductcorpus/wdc-products/",
    "WDC_lspc_v2_home": "https://webdatacommons.org/largescaleproductcorpus/v2/index.html",
    "schema_org_product": "https://schema.org/Product",
    "goodrelations_owl": "http://purl.org/goodrelations/v1",
    "gs1_vocab": "https://gs1.org/voc/",
    "oops_api": "https://oops.linkeddata.es/rest",
}

try:
    import requests

    for name, url in CANDIDATES.items():
        entry = {"url": url}
        try:
            r = requests.head(url, timeout=25, allow_redirects=True)
            if r.status_code >= 400:
                r = requests.get(url, timeout=25, stream=True, allow_redirects=True)
            entry["status"] = r.status_code
            entry["reachable"] = r.status_code < 400
            size = r.headers.get("Content-Length")
            entry["content_length_bytes"] = int(size) if size else None
            entry["content_type"] = r.headers.get("Content-Type")
        except Exception as exc:
            entry["reachable"] = False
            entry["error"] = f"{type(exc).__name__}: {exc}"
        REPORT["endpoints"][name] = entry
        flag = "OK     " if entry.get("reachable") else "FAIL   "
        size_gb = entry.get("content_length_bytes")
        size_str = f"{size_gb/1e9:.2f} GB" if size_gb else ""
        print(f"  {flag} {name:24s} {entry.get('status', '-')} {size_str}")
except ImportError:
    print("  requests not installed; skipping endpoint probe")


# ---------------------------------------------------------------------------
# 4. Hugging Face dataset configs
# ---------------------------------------------------------------------------
section("4. HUGGING FACE DATASETS")

HF_CANDIDATES = ["McAuley-Lab/Amazon-Reviews-2023"]

try:
    from huggingface_hub import HfApi

    api = HfApi()
    for repo in HF_CANDIDATES:
        entry = {}
        try:
            info = api.dataset_info(repo)
            entry["exists"] = True
            entry["last_modified"] = str(info.lastModified)
            files = [s.rfilename for s in (info.siblings or [])]
            entry["n_files"] = len(files)
            entry["sample_files"] = files[:15]
        except Exception as exc:
            entry["exists"] = False
            entry["error"] = f"{type(exc).__name__}: {exc}"
        REPORT["huggingface"][repo] = entry
        print(f"  {'OK  ' if entry.get('exists') else 'FAIL'} {repo} "
              f"({entry.get('n_files', '-')} files)")
except ImportError:
    print("  huggingface_hub not installed; skipping")
    REPORT["huggingface"]["error"] = "huggingface_hub not installed"


# ---------------------------------------------------------------------------
# 5. Java and OWL reasoner
# ---------------------------------------------------------------------------
section("5. JAVA AND OWL REASONER")

java = shutil.which("java")
REPORT["java_reasoner"]["java_path"] = java
if java:
    try:
        out = subprocess.run(
            [java, "-version"], capture_output=True, text=True, timeout=30
        )
        REPORT["java_reasoner"]["java_version"] = (out.stderr or out.stdout).strip()
    except Exception as exc:
        REPORT["java_reasoner"]["java_version"] = f"error: {exc}"
else:
    REPORT["java_reasoner"]["java_version"] = None
    print("  java not found. HermiT via owlready2 will not run without it.")
    print("  In Colab: !apt-get -qq install -y default-jre")

if java:
    try:
        from owlready2 import World, Thing, sync_reasoner

        w = World()
        onto = w.get_ontology("http://example.org/probe.owl")
        with onto:
            class A(Thing):
                pass

            class B(A):
                pass
        sync_reasoner(w, debug=0)
        REPORT["java_reasoner"]["hermit_smoke_test"] = "passed"
        print("  OK   HermiT smoke test passed")
    except Exception as exc:
        REPORT["java_reasoner"]["hermit_smoke_test"] = f"{type(exc).__name__}: {exc}"
        print(f"  FAIL HermiT smoke test: {exc}")


# ---------------------------------------------------------------------------
# 6. Write report
# ---------------------------------------------------------------------------
section("6. REPORT")

path = os.path.abspath("probe_report.json")
with open(path, "w") as fh:
    json.dump(REPORT, fh, indent=2)
print(f"  written: {path}")
print("  Send this file back before the protocol is frozen.")
