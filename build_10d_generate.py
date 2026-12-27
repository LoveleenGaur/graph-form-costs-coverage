"""
Phase 5b (corrected): generation with a C3 that does not lose information.

The defect in build_10_generate.py
-----------------------------------
kg_grounded() emitted Name, Brand, Product type, normalised colour, normalised
material and dimensions, and NOTHING ELSE. Measured against C2 across 400
products, C3 dropped:

    style   119    colour  88 (179 had one, 91 gained a normalised one)
    shape    38    fabric  33
    finish   13    pattern  8

So C3 prompts carried FEWER facts than C2 on much of the sample. H1 predicts
knowledge-graph grounding raises attribute coverage; had C3 lost, we could not
distinguish "structured grounding is worse" from "we gave the model less".
The contrast was confounded by construction.

The fix
-------
C3 is now a strict superset of C2 in factual content:

  - colour: normalised concept when one exists, otherwise the raw surface
    string, so no product loses its colour
  - material: normalised, including fabric-derived, otherwise the raw string
  - style, pattern, shape, finish: emitted from the graph's attribute
    assertions, which build_06 already recorded
  - product type: value plus parent category from the SKOS hierarchy
  - dimensions and weight as before

A PREFLIGHT CHECK compares the two prompts value-by-value for every product
and REFUSES TO RUN if C3 omits any value C2 supplies. Label differences are
ignored (C2 says "Length", C3 says "Depth" via the schema.org mapping); only
lost values matter.

What must be discarded
----------------------
C1 and C2 generations from the earlier run are unaffected. C3 generations were
produced with the flawed prompt and must be deleted. This script reports how
many C3 rows exist and will not proceed until they are removed; the removal
snippet is printed.

Inputs : sample_400.json, mpkg-kg.ttl, images/
Outputs: <DRIVE>/generations/<model>.jsonl, generation_progress.json
"""

import gc
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

MAX_MINUTES = 150
MAX_NEW_TOKENS = 220
SEED = 20260829

DRIVE = "/content/drive/MyDrive/mpkg-paper"
OUT_DIR = os.path.join(DRIVE, "generations")
IMAGE_DIR = "images"

MODELS = [
    ("smolvlm-500m", "HuggingFaceTB/SmolVLM-500M-Instruct"),
    ("qwen2vl-2b",   "Qwen/Qwen2-VL-2B-Instruct"),
    ("phi35-vision", "microsoft/Phi-3.5-vision-instruct"),
]
CONDITIONS = ["C1_prompt_only", "C2_flat", "C3_kg_grounded",
              "C4_graph_jsonld"]

TASK = ("Write a short product demonstration description for a direct-selling "
        "presentation. Describe the product's visible and stated attributes "
        "accurately. Do not invent details.")


def section(t):
    print("\n" + "=" * 70)
    print(t, flush=True)
    print("=" * 70, flush=True)


# ---------------------------------------------------------------------------
section("1. INPUTS")

for f in ("sample_400.json", "mpkg-kg.ttl"):
    if not os.path.exists(f):
        sys.exit(f"{f} not found.")
if not os.path.isdir(IMAGE_DIR):
    sys.exit(f"{IMAGE_DIR}/ not found. Run build_09_images.py first.")
if not os.path.isdir(DRIVE):
    sys.exit("Drive not mounted. Checkpoints would be lost; refusing to run.")
os.makedirs(OUT_DIR, exist_ok=True)

with open("sample_400.json") as fh:
    sample = json.load(fh)
usable = [i for i in sample if os.path.exists(os.path.join(IMAGE_DIR, f"{i}.jpg"))]
print(f"  products with an image: {len(usable)} of {len(sample)}")

from rdflib import Graph, Namespace
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
GR = Namespace("http://purl.org/goodrelations/v1#")
D = Namespace("https://w3id.org/mpkg/data/")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")
print(f"  graph: {len(g)} triples")


def en(field):
    return [it["value"] for it in (field or [])
            if isinstance(it, dict)
            and str(it.get("language_tag", "")).startswith("en_US")
            and it.get("value")]


def label(node):
    for l in g.objects(node, SKOS.prefLabel):
        return str(l)
    for l in g.objects(node, SDO.name):
        return str(l)
    return str(node).rsplit("/", 1)[-1]


def assertions(item_id):
    """Attribute assertions recorded by build_06, keyed by field name."""
    out = defaultdict(list)
    prod = D[f"product/{item_id}"]
    for a in g.objects(prod, SDO.additionalProperty):
        names = [str(x) for x in g.objects(a, SDO.name)]
        vals = [str(x) for x in g.objects(a, SDO.value)]
        if names and vals:
            out[names[0]].append(vals[0])
    return out


# ---------------------------------------------------------------------------
section("2. BUILD PROMPTS")


def flat_metadata(rec):
    """C2: unchanged from the original run, so existing C2 output stays valid."""
    lines = []
    for key, lab in (("item_name", "Name"), ("brand", "Brand")):
        v = en(rec.get(key)) or [x.get("value") for x in (rec.get(key) or [])
                                 if isinstance(x, dict) and x.get("value")]
        if v:
            lines.append(f"{lab}: {v[0]}")
    pt = (rec.get("product_type") or [{}])[0]
    if isinstance(pt, dict) and pt.get("value"):
        lines.append(f"Product type: {pt['value']}")
    for key, lab in (("color", "Color"), ("material", "Material"),
                     ("style", "Style"), ("fabric_type", "Fabric"),
                     ("pattern", "Pattern"), ("item_shape", "Shape"),
                     ("finish_type", "Finish")):
        v = en(rec.get(key))
        if v:
            lines.append(f"{lab}: {v[0]}")
    dims = rec.get("item_dimensions") or {}
    if isinstance(dims, dict):
        for k in ("height", "width", "length"):
            e = dims.get(k)
            if isinstance(e, dict):
                nv = e.get("normalized_value") or {}
                val, unit = nv.get("value", e.get("value")), nv.get("unit", e.get("unit"))
                if val is not None:
                    lines.append(f"{k.capitalize()}: {val} {unit or ''}".strip())
    w = rec.get("item_weight")
    if isinstance(w, list) and w and isinstance(w[0], dict):
        nv = w[0].get("normalized_value") or {}
        val, unit = nv.get("value", w[0].get("value")), nv.get("unit", w[0].get("unit"))
        if val is not None:
            lines.append(f"Weight: {val} {unit or ''}".strip())
    for bp in en(rec.get("bullet_point"))[:6]:
        lines.append(f"- {bp}")
    return "\n".join(lines)


def kg_grounded(item_id, rec):
    """C3: everything C2 has, plus what the graph adds. Never less."""
    prod = D[f"product/{item_id}"]
    ass = assertions(item_id)
    lines = []

    for o in g.objects(prod, SDO.name):
        lines.append(f"Name: {o}")
        break
    for o in g.objects(prod, SDO.brand):
        lines.append(f"Brand: {label(o)}")
        break

    for t in g.objects(prod, MPKG.hasProductType):
        parents = [label(p) for p in g.objects(t, SKOS.broader)]
        lines.append(f"Product type: {label(t)}"
                     + (f" (category: {parents[0]})" if parents else ""))
        break

    # Colour: normalised where available, RAW OTHERWISE. Never dropped.
    cols = sorted({label(c) for c in g.objects(prod, MPKG.hasNormalizedColor)})
    raw_cols = en(rec.get("color"))
    if cols:
        lines.append(f"Colour (normalised): {', '.join(cols)}")
        if raw_cols and raw_cols[0].strip().lower() not in {c.lower() for c in cols}:
            lines.append(f"Colour (as listed): {raw_cols[0]}")
    elif raw_cols:
        lines.append(f"Colour: {raw_cols[0]}")

    # Material: normalised, fabric-derived marked, raw kept if unmatched.
    asserted_mat = {str(o).strip().lower() for o in g.objects(prod, SDO.material)}
    fabric = {label(o) for o in g.objects(prod, MPKG.hasFabricType)}
    norm_mats = sorted({label(o) for o in g.objects(prod, MPKG.hasNormalizedMaterial)})
    if norm_mats:
        for m in norm_mats:
            suffix = " (derived from fabric type)" if (m in fabric and
                                                       m.lower() not in asserted_mat) else ""
            lines.append(f"Material: {m}{suffix}")
    # The raw string is kept whenever the normalised concepts do not already
    # carry it verbatim. Normalisation drops composition proportions
    # ("100% Cotton" -> "cotton") and silently omits materials outside the
    # controlled vocabulary ("zinc alloy", "rubber wood"). Without this, C3 is
    # not a superset of C2 and the H1/H2 contrast is confounded.
    raw_mat = en(rec.get("material"))
    if raw_mat:
        covered = raw_mat[0].strip().lower() in {m.lower() for m in norm_mats}
        if not covered:
            lines.append(f"Material (as listed): {raw_mat[0]}")
    raw_fab = en(rec.get("fabric_type"))
    if raw_fab:
        covered = raw_fab[0].strip().lower() in {f_.lower() for f_ in fabric}
        if not covered:
            lines.append(f"Fabric (as listed): {raw_fab[0]}")

    # Attributes the earlier C3 silently dropped.
    for field, lab in (("style", "Style"), ("pattern", "Pattern"),
                       ("item_shape", "Shape"), ("finish_type", "Finish")):
        vals = ass.get(field) or en(rec.get(field))
        if vals:
            lines.append(f"{lab}: {vals[0]}")

    for prop, name in ((SDO.height, "Height"), (SDO.width, "Width"),
                       (SDO.depth, "Depth"), (SDO.weight, "Weight")):
        for q in g.objects(prod, prop):
            vals = list(g.objects(q, SDO.value))
            units = [str(u) for u in g.objects(q, GR.hasUnitOfMeasurement)]
            if vals:
                lines.append(f"{name}: {vals[0]} {units[0] if units else ''}".strip())
            break

    for bp in en(rec.get("bullet_point"))[:6]:
        lines.append(f"- {bp}")
    return "\n".join(lines)


def graph_jsonld(iid, rec):
    """C4: the graph AS a graph, in JSON-LD.

    C3 flattens the ontology into key-value lines. C4 preserves what C3 throws
    away: typed relations, nested concept objects, the SKOS category hierarchy,
    and provenance on derived attributes.

    JSON-LD rather than Turtle deliberately. Turtle would confound structure
    with syntax familiarity: a small model doing worse on Turtle might be
    reacting to unfamiliar notation rather than to structure. JSON-LD is a W3C
    graph serialisation carrying the same information, in a syntax these models
    have seen extensively. The manipulation is therefore structure, not
    notation.
    """
    prod = D[f"product/{iid}"]
    ass = assertions(iid)
    node = {
        "@context": {
            "sdo": "https://schema.org/",
            "mpkg": "https://w3id.org/mpkg/ontology#",
            "skos": "http://www.w3.org/2004/02/skos/core#",
        },
        "@id": f"mpkg:product/{iid}",
        "@type": ["sdo:Product", "mpkg:Product"],
    }

    for o in g.objects(prod, SDO.name):
        node["sdo:name"] = str(o)
        break
    for o in g.objects(prod, SDO.brand):
        node["sdo:brand"] = {"@type": "sdo:Brand", "sdo:name": label(o)}
        break

    for t in g.objects(prod, MPKG.hasProductType):
        pt = {"@type": "mpkg:ProductType", "skos:prefLabel": label(t)}
        parents = [label(x) for x in g.objects(t, SKOS.broader)]
        if parents:
            pt["skos:broader"] = {"@type": "skos:Concept",
                                  "skos:prefLabel": parents[0]}
        node["mpkg:hasProductType"] = pt
        break

    cols = sorted({label(c) for c in g.objects(prod, MPKG.hasNormalizedColor)})
    if cols:
        node["mpkg:hasNormalizedColor"] = [
            {"@type": "mpkg:NormalizedColor", "skos:prefLabel": c} for c in cols]
    raw_cols = en(rec.get("color"))
    if raw_cols and (not cols or raw_cols[0].strip().lower()
                     not in {c.lower() for c in cols}):
        node["sdo:color"] = raw_cols[0]

    fabric = {label(o) for o in g.objects(prod, MPKG.hasFabricType)}
    asserted_mat = {str(o).strip().lower() for o in g.objects(prod, SDO.material)}
    mats = []
    for m in sorted({label(o) for o in g.objects(prod, MPKG.hasNormalizedMaterial)}):
        entry = {"@type": "mpkg:NormalizedMaterial", "skos:prefLabel": m}
        if m in fabric and m.lower() not in asserted_mat:
            entry["mpkg:derivationMethod"] = "mpkg:Inferred"
            entry["mpkg:sourceField"] = "fabric_type"
        else:
            entry["mpkg:derivationMethod"] = "mpkg:Asserted"
        mats.append(entry)
    if mats:
        node["mpkg:hasNormalizedMaterial"] = mats
    raw_mat = en(rec.get("material"))
    if raw_mat and raw_mat[0].strip().lower() not in {m.lower() for m in
                                                     (fabric | asserted_mat)}:
        node["sdo:material"] = raw_mat[0]
    raw_fab = en(rec.get("fabric_type"))
    if raw_fab and raw_fab[0].strip().lower() not in {f_.lower() for f_ in fabric}:
        node["mpkg:hasFabricType"] = raw_fab[0]

    for field, key in (("style", "mpkg:style"), ("pattern", "sdo:pattern"),
                       ("item_shape", "mpkg:shape"),
                       ("finish_type", "mpkg:finish")):
        vals = ass.get(field) or en(rec.get(field))
        if vals:
            node[key] = vals[0]

    for prop, key in ((SDO.height, "sdo:height"), (SDO.width, "sdo:width"),
                      (SDO.depth, "sdo:depth"), (SDO.weight, "sdo:weight")):
        for q in g.objects(prod, prop):
            vals = list(g.objects(q, SDO.value))
            units = [str(u) for u in g.objects(q, GR.hasUnitOfMeasurement)]
            if vals:
                node[key] = {"@type": "sdo:QuantitativeValue",
                             "sdo:value": str(vals[0])}
                if units:
                    node[key]["gr:hasUnitOfMeasurement"] = units[0]
            break

    bullets = en(rec.get("bullet_point"))[:6]
    if bullets:
        node["sdo:description"] = bullets

    return json.dumps(node, ensure_ascii=False, indent=1)


PROMPTS = {}
for iid in usable:
    rec = sample[iid]
    PROMPTS[iid] = {
        "C1_prompt_only": TASK,
        "C2_flat": TASK + "\n\nProduct data:\n" + flat_metadata(rec),
        "C3_kg_grounded": TASK + "\n\nProduct data:\n" + kg_grounded(iid, rec),
        "C4_graph_jsonld": TASK + "\n\nProduct data as a knowledge graph "
                                  "(JSON-LD):\n" + graph_jsonld(iid, rec),
    }

lens = {c: sorted(len(PROMPTS[i][c]) for i in usable) for c in CONDITIONS}
print("  prompt characters, median:")
for c in CONDITIONS:
    print(f"    {c:16s} {lens[c][len(lens[c])//2]:6d}")


# ---------------------------------------------------------------------------
section("3. PREFLIGHT: C3 MUST NOT LOSE FACTS")

def values_of(prompt):
    """Values only, labels ignored, so 'Length: 22 inches' matches 'Depth: 22 inches'."""
    out = set()
    for line in prompt.split("\n"):
        line = line.strip()
        if not line or line.startswith("-"):
            continue
        if ":" in line:
            v = line.split(":", 1)[1]
        else:
            v = line
        v = re.sub(r"\s+", " ", v.strip().lower())
        # strip the parenthetical the graph appends
        v = re.sub(r"\s*\(category:[^)]*\)", "", v)
        if v:
            out.add(v)
    return out


TOKEN = re.compile(r"[a-z0-9.]+")
NUMBER = re.compile(r"^[\d.]+$")


def covered_by(value, c3_values, c3_tokens, c3_numbers):
    """Is this C2 value carried by C3, allowing for form differences?

    Three ways a value counts as present, none of which hides a real loss:
      1. verbatim
      2. every content token appears somewhere in C3, which covers compounds
         split across lines ("aluminum/ steel" -> "aluminum" + "steel") and
         suffixed lines ("pvc" -> "pvc (derived from fabric type)")
      3. numeric values match within 0.1%, which covers the reduced precision
         of floats serialised into the graph
         ("0.0491189919736 pounds" -> "0.04911899 pounds")

    A genuinely absent value still fails: "100% cotton" fails on the missing
    "100", and "zinc alloy" fails on both tokens.
    """
    if value in c3_values:
        return True
    toks = set(TOKEN.findall(value))
    content = {t for t in toks if len(t) > 2 or NUMBER.match(t)}
    if content and content <= c3_tokens:
        return True
    nums = [t for t in toks if NUMBER.match(t)]
    words = {t for t in toks if not NUMBER.match(t) and len(t) > 2}
    if nums and words <= c3_tokens:
        try:
            target = float(nums[0])
        except ValueError:
            return False
        for got in c3_numbers:
            if target == got:
                return True
            if target and abs(got - target) / abs(target) <= 0.001:
                return True
    return False


def json_values(prompt):
    """Values from the JSON-LD body, so C4 can be checked like the others.

    The body is valid JSON, so it is parsed and walked rather than scraped with
    a regex. An earlier regex version missed every array element except the
    last, which would have let the preflight pass a C4 prompt that had silently
    dropped bullet points.
    """
    body = prompt.split("(JSON-LD):\n", 1)[-1]
    try:
        obj = json.loads(body)
    except json.JSONDecodeError:
        return set()

    out = set()

    def walk(node, key=None):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("@context", "@id", "@type"):
                    continue
                walk(v, k)
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str):
            v = re.sub(r"\s+", " ", node.strip().lower())
            if v and not v.startswith(("sdo:", "mpkg:", "skos:", "gr:", "http")):
                out.add(v)
        elif node is not None:
            out.add(str(node).lower())

    walk(obj)
    return out


losses = []
losses_c4 = []
for iid in usable:
    v2 = values_of(PROMPTS[iid]["C2_flat"])
    v3 = values_of(PROMPTS[iid]["C3_kg_grounded"])
    v4 = json_values(PROMPTS[iid]["C4_graph_jsonld"])
    t4 = set()
    n4 = []
    for v in v4:
        for t in TOKEN.findall(v):
            t4.add(t)
            if NUMBER.match(t):
                try:
                    n4.append(float(t))
                except ValueError:
                    pass
    lost4 = [v for v in sorted(v2) if not covered_by(v, v4, t4, n4)]
    if lost4:
        losses_c4.append((iid, lost4[:5]))
    c3_tokens = set()
    c3_numbers = []
    for v in v3:
        for t in TOKEN.findall(v):
            c3_tokens.add(t)
            if NUMBER.match(t):
                try:
                    c3_numbers.append(float(t))
                except ValueError:
                    pass
    lost = [v for v in sorted(v2)
            if not covered_by(v, v3, c3_tokens, c3_numbers)]
    if lost:
        losses.append((iid, lost[:5]))

print(f"  products where C3 omits a C2 value: {len(losses)} of {len(usable)}")
for iid, lost in losses[:10]:
    print(f"    {iid}: {lost}")

print(f"  products where C4 omits a C2 value: {len(losses_c4)} of {len(usable)}")
for iid, lost in losses_c4[:10]:
    print(f"    {iid}: {lost}")

if losses or losses_c4:
    print("\n  REFUSING TO RUN. C3 must be a factual superset of C2, otherwise")
    print("  H1 and H2 cannot distinguish 'structured grounding is worse' from")
    print("  'C3 was given less information'. Fix kg_grounded() first.")
    sys.exit(1)
print("  OK: C3 and C4 each carry every value C2 carries.")


# ---------------------------------------------------------------------------
section("4. STALE C3 CHECK")

stale = 0
for fn in os.listdir(OUT_DIR):
    if not fn.endswith(".jsonl"):
        continue
    for line in open(os.path.join(OUT_DIR, fn)):
        try:
            r = json.loads(line)
        except Exception:
            continue
        if r.get("condition") == "C3_kg_grounded":
            stale += 1

if stale:
    print(f"  {stale} C3 rows exist from the FLAWED prompt and must be removed.")
    print("  C1 and C2 rows are unaffected. Run this, then rerun the script:\n")
    print("""import json, os
OUT = "/content/drive/MyDrive/mpkg-paper/generations"
for fn in os.listdir(OUT):
    if not fn.endswith(".jsonl"): continue
    p = os.path.join(OUT, fn)
    keep = [l for l in open(p)
            if json.loads(l).get("condition") != "C3_kg_grounded"]
    open(p, "w").writelines(keep)
    print(fn, "->", len(keep), "rows kept")""")
    sys.exit(0)
print("  no stale C3 rows")


# ---------------------------------------------------------------------------
section("5. RESUME STATE")

done = set()
for fn in os.listdir(OUT_DIR):
    if not fn.endswith(".jsonl"):
        continue
    for line in open(os.path.join(OUT_DIR, fn)):
        try:
            r = json.loads(line)
            done.add((r["model"], r["condition"], r["item_id"]))
        except Exception:
            continue
total = len(MODELS) * len(CONDITIONS) * len(usable)
print(f"  complete: {len(done)} of {total}")


# ---------------------------------------------------------------------------
section("6. GENERATE")

import torch
from PIL import Image

torch.manual_seed(SEED)
started = time.time()
deadline = started + MAX_MINUTES * 60


def load_model(repo):
    from transformers import AutoProcessor
    import transformers
    proc = AutoProcessor.from_pretrained(repo, trust_remote_code=True)
    last = None
    for cls_name in ("AutoModelForImageTextToText", "AutoModelForVision2Seq",
                     "AutoModelForCausalLM"):
        cls = getattr(transformers, cls_name, None)
        if cls is None:
            continue
        try:
            m = cls.from_pretrained(repo, torch_dtype=torch.float16,
                                    device_map="cuda", trust_remote_code=True)
            m.eval()
            print(f"    loaded via {cls_name}")
            return proc, m, cls_name
        except Exception as exc:
            last = f"{cls_name}: {type(exc).__name__}: {exc}"
    raise RuntimeError(f"no loader worked. last -> {last}")


def generate(proc, model, image, prompt):
    messages = [{"role": "user", "content": [
        {"type": "image"}, {"type": "text", "text": prompt}]}]
    try:
        text = proc.apply_chat_template(messages, add_generation_prompt=True,
                                        tokenize=False)
    except Exception:
        text = prompt
    inputs = proc(images=image, text=text, return_tensors="pt").to("cuda")
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS,
                             do_sample=False, temperature=None, top_p=None)
    return proc.decode(out[0][inputs["input_ids"].shape[1]:],
                       skip_special_tokens=True).strip()


stop = False
for model_key, repo in MODELS:
    if stop:
        break
    remaining = [(c, i) for c in CONDITIONS for i in usable
                 if (model_key, c, i) not in done]
    if not remaining:
        print(f"\n  {model_key}: complete")
        continue
    print(f"\n  {model_key}: {len(remaining)} outstanding")
    try:
        proc, model, cls_used = load_model(repo)
    except Exception as exc:
        print(f"    LOAD FAILED: {exc}")
        continue

    try:
        c, i = remaining[0]
        img = Image.open(os.path.join(IMAGE_DIR, f"{i}.jpg")).convert("RGB")
        t0 = time.time()
        txt = generate(proc, model, img, PROMPTS[i][c])
        print(f"    smoke test OK: {len(txt)} chars in {time.time()-t0:.1f}s")
        print(f"      {txt[:160]}")
        if not txt.strip():
            raise RuntimeError("empty smoke test output")
    except Exception as exc:
        print(f"    SMOKE TEST FAILED: {exc}")
        del model
        gc.collect(); torch.cuda.empty_cache()
        continue

    path = os.path.join(OUT_DIR, f"{model_key}.jsonl")
    n = 0
    for c, i in remaining:
        if time.time() > deadline:
            print(f"\n    time limit reached; stopping cleanly")
            stop = True
            break
        try:
            img = Image.open(os.path.join(IMAGE_DIR, f"{i}.jpg")).convert("RGB")
            t0 = time.time()
            txt = generate(proc, model, img, PROMPTS[i][c])
            row = {"model": model_key, "model_repo": repo, "loader": cls_used,
                   "condition": c, "item_id": i,
                   "prompt_chars": len(PROMPTS[i][c]), "output": txt,
                   "output_chars": len(txt), "seconds": round(time.time()-t0, 2),
                   "max_new_tokens": MAX_NEW_TOKENS, "seed": SEED,
                   "prompt_build": "build_10d",
                   "generated_utc": datetime.now(timezone.utc).isoformat()}
        except Exception as exc:
            row = {"model": model_key, "condition": c, "item_id": i,
                   "error": f"{type(exc).__name__}: {exc}",
                   "prompt_build": "build_10d",
                   "generated_utc": datetime.now(timezone.utc).isoformat()}
        with open(path, "a") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        done.add((model_key, c, i))
        n += 1
        if n % 25 == 0:
            el = time.time() - started
            rate = n / el
            print(f"    {n}/{len(remaining)}  {rate*60:.1f}/min  "
                  f"~{(len(remaining)-n)/rate/60:.0f} min left", flush=True)
    print(f"    wrote {n}")
    del model
    gc.collect()
    torch.cuda.empty_cache()


# ---------------------------------------------------------------------------
section("7. PROGRESS")

per = Counter()
for fn in os.listdir(OUT_DIR):
    if not fn.endswith(".jsonl"):
        continue
    for line in open(os.path.join(OUT_DIR, fn)):
        try:
            r = json.loads(line)
            per[(r["model"], r["condition"])] += 1
        except Exception:
            continue
completed = sum(per.values())
print(f"  completed {completed} of {total}")
for k in sorted(per):
    print(f"    {k[0]:14s} {k[1]:16s} {per[k]:5d} / {len(usable)}")

with open("generation_progress.json", "w") as fh:
    json.dump({"generated_utc": datetime.now(timezone.utc).isoformat(),
               "completed": completed, "total_required": total,
               "by_model_condition": {f"{k[0]}|{k[1]}": v for k, v in per.items()},
               "elapsed_minutes": round((time.time()-started)/60, 1)},
              fh, indent=2)
print("\n  Rerun to continue.")
