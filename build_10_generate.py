"""
Phase 5b: The generation experiment (RQ1, RQ3).

3 models x 3 conditions x 400 products = 3,600 generations.

Built for interrupted sessions
------------------------------
Every generation is appended to a JSONL file ON DRIVE and flushed to disk
immediately. An interruption costs ONE generation, never a session.

  - resume: completed (model, condition, item_id) keys are read at startup and
    skipped, so re-running simply continues
  - MAX_MINUTES: the run exits cleanly before Colab's session limit rather than
    being killed mid-write
  - one model is loaded at a time and freed before the next, to stay inside
    15.6 GB of VRAM
  - a smoke test runs before the real loop, because transformers is at 5.15.1,
    a major version above the prior study, and the loading APIs may have moved

Conditions (Protocol v1.3 section 7)
------------------------------------
  C1 prompt_only   image + scaffolded prompt, no product data
  C2 flat          image + raw ABO metadata as flat key-value text
  C3 kg_grounded   image + attributes from the normalised knowledge graph,
                   including materials recovered by reasoning, each marked

Decoding is greedy with a fixed seed and an identical token budget across
conditions, so sampling variance is not a confound and length is controlled.

Inputs : sample_400.json, mpkg-kg.ttl, images/
Outputs: <DRIVE>/generations/<model>.jsonl, generation_progress.json
"""

import gc
import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MAX_MINUTES = 150            # exit cleanly before Colab drops the session
MAX_NEW_TOKENS = 220         # identical across conditions: length control
SEED = 20260829

DRIVE = "/content/drive/MyDrive/mpkg-paper"
OUT_DIR = os.path.join(DRIVE, "generations")
IMAGE_DIR = "images"

MODELS = [
    ("smolvlm-500m", "HuggingFaceTB/SmolVLM-500M-Instruct"),
    ("qwen2vl-2b",   "Qwen/Qwen2-VL-2B-Instruct"),
    ("phi35-vision", "microsoft/Phi-3.5-vision-instruct"),
]

CONDITIONS = ["C1_prompt_only", "C2_flat", "C3_kg_grounded"]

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
if len(usable) < len(sample):
    print(f"  excluded (no image): {sorted(set(sample) - set(usable))[:10]}")


# ---------------------------------------------------------------------------
section("2. BUILD PROMPTS")

from rdflib import Graph, Namespace
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
D = Namespace("https://w3id.org/mpkg/data/")

g = Graph()
g.parse("mpkg-kg.ttl", format="turtle")
print(f"  graph: {len(g)} triples")


def en(field):
    return [it["value"] for it in (field or [])
            if isinstance(it, dict)
            and str(it.get("language_tag", "")).startswith("en_US")
            and it.get("value")]


def flat_metadata(rec):
    """C2: the raw ABO record as flat key-value text."""
    lines = []
    for key, label in (("item_name", "Name"), ("brand", "Brand")):
        v = en(rec.get(key)) or [x.get("value") for x in (rec.get(key) or [])
                                 if isinstance(x, dict) and x.get("value")]
        if v:
            lines.append(f"{label}: {v[0]}")
    pt = (rec.get("product_type") or [{}])[0]
    if isinstance(pt, dict) and pt.get("value"):
        lines.append(f"Product type: {pt['value']}")
    for key, label in (("color", "Color"), ("material", "Material"),
                       ("style", "Style"), ("fabric_type", "Fabric"),
                       ("pattern", "Pattern"), ("item_shape", "Shape"),
                       ("finish_type", "Finish")):
        v = en(rec.get(key))
        if v:
            lines.append(f"{label}: {v[0]}")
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


def label(node):
    for l in g.objects(node, SKOS.prefLabel):
        return str(l)
    for l in g.objects(node, SDO.name):
        return str(l)
    return str(node).rsplit("/", 1)[-1]


def kg_grounded(item_id, rec):
    """C3: typed, normalised attributes from the graph, derivations marked."""
    prod = D[f"product/{item_id}"]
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

    cols = sorted({label(c) for c in g.objects(prod, MPKG.hasNormalizedColor)})
    if cols:
        lines.append(f"Colour (normalised): {', '.join(cols)}")

    asserted_mat = {str(o).strip().lower() for o in g.objects(prod, SDO.material)}
    fabric = {label(o) for o in g.objects(prod, MPKG.hasFabricType)}
    for m in sorted({label(o) for o in g.objects(prod, MPKG.hasNormalizedMaterial)}):
        if m.lower() in asserted_mat:
            lines.append(f"Material: {m}")
        elif m in fabric:
            lines.append(f"Material: {m} (derived from fabric type)")
        else:
            lines.append(f"Material: {m}")

    for prop, name in ((SDO.height, "Height"), (SDO.width, "Width"),
                       (SDO.depth, "Depth"), (SDO.weight, "Weight")):
        for q in g.objects(prod, prop):
            vals = list(g.objects(q, SDO.value))
            units = [str(u) for u in g.objects(
                q, Namespace("http://purl.org/goodrelations/v1#").hasUnitOfMeasurement)]
            if vals:
                lines.append(f"{name}: {vals[0]} {units[0] if units else ''}".strip())
            break

    for bp in en(rec.get("bullet_point"))[:6]:
        lines.append(f"- {bp}")
    return "\n".join(lines)


PROMPTS = {}
for iid in usable:
    rec = sample[iid]
    PROMPTS[iid] = {
        "C1_prompt_only": TASK,
        "C2_flat": TASK + "\n\nProduct data:\n" + flat_metadata(rec),
        "C3_kg_grounded": TASK + "\n\nProduct data:\n" + kg_grounded(iid, rec),
    }

lens = {c: [len(PROMPTS[i][c]) for i in usable] for c in CONDITIONS}
print("  prompt characters, median by condition:")
for c in CONDITIONS:
    v = sorted(lens[c])
    print(f"    {c:16s} {v[len(v)//2]:6d}")
ex = usable[0]
print(f"\n  example C3 for {ex}:")
for line in PROMPTS[ex]["C3_kg_grounded"].split("\n")[2:10]:
    print(f"    {line[:90]}")


# ---------------------------------------------------------------------------
section("3. RESUME STATE")

done = set()
for fn in os.listdir(OUT_DIR):
    if not fn.endswith(".jsonl"):
        continue
    with open(os.path.join(OUT_DIR, fn)) as fh:
        for line in fh:
            try:
                r = json.loads(line)
                done.add((r["model"], r["condition"], r["item_id"]))
            except Exception:
                continue

total = len(MODELS) * len(CONDITIONS) * len(usable)
print(f"  already complete: {len(done)} of {total}")
by_model = Counter(k[0] for k in done)
for m, _ in MODELS:
    print(f"    {m:16s} {by_model.get(m, 0):5d} / {len(CONDITIONS)*len(usable)}")


# ---------------------------------------------------------------------------
section("4. GENERATE")

import torch
from PIL import Image

torch.manual_seed(SEED)
started = time.time()
deadline = started + MAX_MINUTES * 60


def load_model(repo):
    """transformers 5.x class names are not assumed; candidates are tried."""
    from transformers import AutoProcessor
    proc = AutoProcessor.from_pretrained(repo, trust_remote_code=True)
    last = None
    for cls_name in ("AutoModelForImageTextToText", "AutoModelForVision2Seq",
                     "AutoModelForCausalLM"):
        try:
            import transformers
            cls = getattr(transformers, cls_name, None)
            if cls is None:
                continue
            m = cls.from_pretrained(
                repo, torch_dtype=torch.float16, device_map="cuda",
                trust_remote_code=True,
            )
            m.eval()
            print(f"    loaded via {cls_name}")
            return proc, m, cls_name
        except Exception as exc:
            last = f"{cls_name}: {type(exc).__name__}: {exc}"
            continue
    raise RuntimeError(f"no loader worked. last error -> {last}")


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
    gen = out[0][inputs["input_ids"].shape[1]:]
    return proc.decode(gen, skip_special_tokens=True).strip()


stop = False
for model_key, repo in MODELS:
    if stop:
        break
    remaining = [(c, i) for c in CONDITIONS for i in usable
                 if (model_key, c, i) not in done]
    if not remaining:
        print(f"\n  {model_key}: complete, skipping")
        continue

    print(f"\n  {model_key}: {len(remaining)} generations outstanding")
    print(f"    loading {repo}")
    try:
        proc, model, cls_used = load_model(repo)
    except Exception as exc:
        print(f"    LOAD FAILED: {exc}")
        print("    skipping this model; rerun after resolving")
        continue

    # Smoke test before committing to the full run.
    try:
        c, i = remaining[0]
        img = Image.open(os.path.join(IMAGE_DIR, f"{i}.jpg")).convert("RGB")
        t0 = time.time()
        txt = generate(proc, model, img, PROMPTS[i][c])
        dt = time.time() - t0
        print(f"    smoke test OK: {len(txt)} chars in {dt:.1f}s")
        print(f"      {txt[:160]}")
        if not txt.strip():
            print("    EMPTY OUTPUT on smoke test. Skipping this model.")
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
            print(f"\n    time limit ({MAX_MINUTES} min) reached; stopping cleanly")
            stop = True
            break
        try:
            img = Image.open(os.path.join(IMAGE_DIR, f"{i}.jpg")).convert("RGB")
            t0 = time.time()
            txt = generate(proc, model, img, PROMPTS[i][c])
            elapsed = time.time() - t0
            row = {
                "model": model_key, "model_repo": repo, "loader": cls_used,
                "condition": c, "item_id": i,
                "prompt_chars": len(PROMPTS[i][c]),
                "output": txt, "output_chars": len(txt),
                "seconds": round(elapsed, 2),
                "max_new_tokens": MAX_NEW_TOKENS, "seed": SEED,
                "generated_utc": datetime.now(timezone.utc).isoformat(),
            }
        except Exception as exc:
            row = {"model": model_key, "condition": c, "item_id": i,
                   "error": f"{type(exc).__name__}: {exc}",
                   "generated_utc": datetime.now(timezone.utc).isoformat()}

        # Append and force to disk immediately. This is the whole point.
        with open(path, "a") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        done.add((model_key, c, i))
        n += 1

        if n % 25 == 0:
            el = time.time() - started
            rate = n / el
            left = len(remaining) - n
            print(f"    {n}/{len(remaining)}  {rate*60:.1f}/min  "
                  f"~{left/rate/60:.0f} min left for this model", flush=True)

    print(f"    wrote {n} generations to {path}")
    del model
    gc.collect()
    torch.cuda.empty_cache()


# ---------------------------------------------------------------------------
section("5. PROGRESS")

done_now = Counter()
errors = Counter()
for fn in os.listdir(OUT_DIR):
    if not fn.endswith(".jsonl"):
        continue
    with open(os.path.join(OUT_DIR, fn)) as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except Exception:
                continue
            done_now[r["model"]] += 1
            if "error" in r:
                errors[r["model"]] += 1

progress = {
    "generated_utc": datetime.now(timezone.utc).isoformat(),
    "products_usable": len(usable),
    "total_required": total,
    "completed": sum(done_now.values()),
    "by_model": dict(done_now),
    "errors_by_model": dict(errors),
    "max_new_tokens": MAX_NEW_TOKENS,
    "seed": SEED,
    "elapsed_minutes": round((time.time() - started) / 60, 1),
}
with open("generation_progress.json", "w") as fh:
    json.dump(progress, fh, indent=2)

print(f"  completed {sum(done_now.values())} of {total}")
for m, _ in MODELS:
    print(f"    {m:16s} {done_now.get(m,0):5d}  errors {errors.get(m,0)}")
print(f"  elapsed {progress['elapsed_minutes']} min")
print("\n  Rerun this script to continue. Completed generations are skipped.")
