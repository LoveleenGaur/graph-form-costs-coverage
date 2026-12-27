"""
Phase 6: analyses added in response to peer review (Protocol v2.0, amendment 011).

CPU only. No new generations. Everything here is computed from artefacts that
were already deposited: the 3,200 generations, scores.csv, sample_400.json,
mpkg-kg.ttl and linked_asins.json.

These analyses were specified AFTER the results were known, at reviewers'
request. They are post hoc and are labelled exploratory in the manuscript.

What it does
------------
  A. Rebuilds every prompt with the build_10d builders and verifies the rebuilt
     length against the prompt_chars recorded at generation time.
  B. Re-scores every generation attribute by attribute and verifies the result
     against scores.csv.
  C. Locates each recorded attribute inside the C3 and C4 prompts: character
     offset, and for C4 whether the value sits in a top-level literal or inside
     a nested object.
  D. Tests where the C4 coverage loss falls: by attribute type, by nesting, by
     position, and jointly (cluster-robust logistic regression).
  E. Tests whether the C4 penalty tracks prompt length across products.
  F. Tests the output-budget account: truncation at the 220-token cap, output
     length distributions, and the coverage penalty with output length held.
  G. Per-category grounding effects under the preregistered n >= 10 rule, with
     Bonferroni correction across categories.
  H. Pairing integrity (shared catalogue images) and minimum detectable effects
     under the correction actually applied.

Inputs : generations/*.jsonl (or ./*.jsonl), scores.csv, sample_400.json,
         mpkg-kg.ttl, linked_asins.json
Outputs: reviewer_analyses.json, attribute_level.csv
"""

import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter, defaultdict

import numpy as np
from scipy import stats

SEED = 20260829
N_BOOT = 10000
N_CONTRASTS = 6          # pairwise condition contrasts per model (build_12)
CONDS = ["C1_prompt_only", "C2_flat", "C3_kg_grounded", "C4_graph_jsonld"]
MODELS = ["smolvlm-500m", "qwen2vl-2b"]

DATA = sys.argv[1] if len(sys.argv) > 1 else "."
OUT = sys.argv[2] if len(sys.argv) > 2 else "."
P = lambda f: os.path.join(DATA, f)

TASK = ("Write a short product demonstration description for a direct-selling "
        "presentation. Describe the product's visible and stated attributes "
        "accurately. Do not invent details.")


def section(t):
    print("\n" + "=" * 70)
    print(t)
    print("=" * 70)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:16]


# ---------------------------------------------------------------------------
section("0. LOAD")

sample = json.load(open(P("sample_400.json")))
linked = json.load(open(P("linked_asins.json")))

from rdflib import Graph, Namespace
from rdflib.namespace import RDF, SKOS

MPKG = Namespace("https://w3id.org/mpkg/ontology#")
SDO = Namespace("https://schema.org/")
GR = Namespace("http://purl.org/goodrelations/v1#")
D = Namespace("https://w3id.org/mpkg/data/")
g = Graph()
g.parse(P("mpkg-kg.ttl"), format="turtle")
print(f"  graph: {len(g)} triples; products: {len(sample)}")

gens = {}
for m in MODELS:
    fn = P(f"generations/{m}.jsonl")
    if not os.path.exists(fn):
        fn = P(f"{m}.jsonl")
    for line in open(fn):
        r = json.loads(line)
        if "output" in r:
            gens[(r["model"], r["condition"], r["item_id"])] = r
print(f"  generations: {len(gens)}")

scores = {}
for r in csv.DictReader(open(P("scores.csv"))):
    scores[(r["model"], r["condition"], r["item_id"])] = r
items = sorted(sample)


# ---------------------------------------------------------------------------
# Prompt builders: copied verbatim from build_10d_generate.py
# ---------------------------------------------------------------------------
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
    out = defaultdict(list)
    prod = D[f"product/{item_id}"]
    for a in g.objects(prod, SDO.additionalProperty):
        names = [str(x) for x in g.objects(a, SDO.name)]
        vals = [str(x) for x in g.objects(a, SDO.value)]
        if names and vals:
            out[names[0]].append(vals[0])
    return out


def flat_metadata(rec):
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
    cols = sorted({label(c) for c in g.objects(prod, MPKG.hasNormalizedColor)})
    raw_cols = en(rec.get("color"))
    if cols:
        lines.append(f"Colour (normalised): {', '.join(cols)}")
        if raw_cols and raw_cols[0].strip().lower() not in {c.lower() for c in cols}:
            lines.append(f"Colour (as listed): {raw_cols[0]}")
    elif raw_cols:
        lines.append(f"Colour: {raw_cols[0]}")
    asserted_mat = {str(o).strip().lower() for o in g.objects(prod, SDO.material)}
    fabric = {label(o) for o in g.objects(prod, MPKG.hasFabricType)}
    norm_mats = sorted({label(o) for o in g.objects(prod, MPKG.hasNormalizedMaterial)})
    if norm_mats:
        for m in norm_mats:
            suffix = " (derived from fabric type)" if (m in fabric and
                                                       m.lower() not in asserted_mat) else ""
            lines.append(f"Material: {m}{suffix}")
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


def graph_node(iid, rec):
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
    # The raw material string is kept whenever the normalised labels do not
    # already carry it verbatim, mirroring kg_grounded(). This is the fallback
    # the preflight forced into the C4 builder before the C4 run; it is
    # confirmed below by reproducing every recorded prompt length exactly.
    raw_mat = en(rec.get("material"))
    if raw_mat and raw_mat[0].strip().lower() not in {
            e["skos:prefLabel"].lower() for e in mats}:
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
    return node


C3_HEAD = TASK + "\n\nProduct data:\n"
C4_HEAD = TASK + "\n\nProduct data as a knowledge graph (JSON-LD):\n"

# ---------------------------------------------------------------------------
# Scorer: copied verbatim from build_11b_score.py
# ---------------------------------------------------------------------------
COLOUR_SYNONYMS = {
    "grey": "gray", "gray": "gray", "negro": "black", "noir": "black",
    "schwarz": "black", "nero": "black", "preto": "black", "zwart": "black",
    "blanco": "white", "branco": "white", "blau": "blue", "azul": "blue",
    "braun": "brown", "marron": "brown", "cinza": "gray", "verde": "green",
    "amarillo": "yellow", "amarelo": "yellow", "dourado": "gold",
    "silber": "silver", "prata": "silver",
}
NUM_RE = re.compile(r"(\d+(?:\.\d+)?)")


def norm_text(s):
    return re.sub(r"[^a-z0-9%. ]+", " ", str(s).lower())


def tokens(s):
    return set(re.findall(r"[a-z0-9]+", str(s).lower()))


def fold(w):
    if len(w) > 3 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 3 and w.endswith("es") and not w.endswith("ses"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def match_value(value, text, lenient):
    v = str(value).strip()
    if not v:
        return False
    t = norm_text(text)
    nums = NUM_RE.findall(v)
    if nums and len(v) < 40:
        target = float(nums[0])
        for m in NUM_RE.findall(t):
            try:
                got = float(m)
            except ValueError:
                continue
            if got == target:
                return True
            if lenient and target and abs(got - target) / abs(target) <= 0.02:
                return True
        if not lenient:
            return False
    vt = {w for w in tokens(v) if len(w) > 2}
    if not vt:
        return False
    tt = tokens(t)
    if vt <= tt:
        return True
    if not lenient:
        return False
    vt2 = {COLOUR_SYNONYMS.get(fold(w), fold(w)) for w in vt}
    tt2 = {COLOUR_SYNONYMS.get(fold(w), fold(w)) for w in tt}
    return vt2 <= tt2


def truth_of(rec):
    attrs = {}
    b = en(rec.get("brand")) or [x.get("value") for x in (rec.get("brand") or [])
                                 if isinstance(x, dict) and x.get("value")]
    if b:
        attrs["brand"] = b[0]
    for key, name in (("color", "colour"), ("material", "material"),
                      ("style", "style"), ("fabric_type", "fabric"),
                      ("pattern", "pattern"), ("item_shape", "shape"),
                      ("finish_type", "finish")):
        v = en(rec.get(key))
        if v:
            attrs[name] = v[0]
    dims = rec.get("item_dimensions") or {}
    if isinstance(dims, dict):
        for k in ("height", "width", "length"):
            e = dims.get(k)
            if isinstance(e, dict):
                nv = e.get("normalized_value") or {}
                val = nv.get("value", e.get("value"))
                if val is not None:
                    attrs[k] = f"{val}"
    w = rec.get("item_weight")
    if isinstance(w, list) and w and isinstance(w[0], dict):
        nv = w[0].get("normalized_value") or {}
        val = nv.get("value", w[0].get("value"))
        if val is not None:
            attrs["weight"] = f"{val}"
    return attrs


# ---------------------------------------------------------------------------
section("A. REBUILD PROMPTS AND VERIFY AGAINST THE GENERATION RECORD")

PROMPTS, NODES = {}, {}
for iid in items:
    rec = sample[iid]
    NODES[iid] = graph_node(iid, rec)
    PROMPTS[iid] = {
        "C1_prompt_only": TASK,
        "C2_flat": C3_HEAD + flat_metadata(rec),
        "C3_kg_grounded": C3_HEAD + kg_grounded(iid, rec),
        "C4_graph_jsonld": C4_HEAD + json.dumps(NODES[iid], ensure_ascii=False,
                                                indent=1),
    }
mism = 0
for (m, c, iid), r in gens.items():
    if len(PROMPTS[iid][c]) != int(r["prompt_chars"]):
        mism += 1
print(f"  prompt length mismatches vs recorded prompt_chars: {mism} of {len(gens)}")
med = {c: float(np.median([len(PROMPTS[i][c]) for i in items])) for c in CONDS}
print("  median prompt chars:", med)
RES = {"prompt_rebuild": {"mismatches": mism, "n": len(gens), "median_chars": med,
                          "max_chars": {c: max(len(PROMPTS[i][c]) for i in items)
                                        for c in CONDS}}}


# ---------------------------------------------------------------------------
section("B. ATTRIBUTE-LEVEL RE-SCORE AND VERIFY AGAINST scores.csv")

truth = {iid: truth_of(sample[iid]) for iid in items}
bad = 0
for (m, c, iid), r in gens.items():
    attrs = truth[iid]
    if not attrs:
        continue
    hit = sum(1 for v in attrs.values() if match_value(v, r["output"], False))
    if abs(round(hit / len(attrs), 4) - float(scores[(m, c, iid)]["coverage_strict"])) > 1e-9:
        bad += 1
print(f"  coverage_strict disagreements with scores.csv: {bad} of {len(gens)}")
RES["rescore"] = {"disagreements": bad, "n": len(gens)}
n_attr = [len(truth[i]) for i in items]
print(f"  products with >=1 attribute: {sum(1 for n in n_attr if n)}; "
      f"attribute instances: {sum(n_attr)}; median per product: {np.median(n_attr)}")
RES["attributes"] = {"instances": int(sum(n_attr)),
                     "products_with_any": int(sum(1 for n in n_attr if n)),
                     "median_per_product": float(np.median(n_attr)),
                     "by_type": dict(Counter(k for i in items for k in truth[i]))}


# ---------------------------------------------------------------------------
section("C. LOCATE EACH ATTRIBUTE IN THE C3 AND C4 PROMPTS")

STRUCT_PREFIX = ("sdo:", "mpkg:", "skos:", "gr:", "http")
BULLET_KEY = "sdo:description"


def leaves(node, path=()):
    """Yield (path, string) for every content leaf of the JSON-LD node."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("@context", "@id", "@type"):
                continue
            yield from leaves(v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from leaves(v, path + (i,))
    elif isinstance(node, str):
        if not node.startswith(STRUCT_PREFIX):
            yield path, node


OWN_KEYS = {
    "brand": ("sdo:brand",),
    "colour": ("sdo:color", "mpkg:hasNormalizedColor"),
    "material": ("sdo:material", "mpkg:hasNormalizedMaterial"),
    "fabric": ("mpkg:hasFabricType", "mpkg:hasNormalizedMaterial"),
    "style": ("mpkg:style",), "pattern": ("sdo:pattern",),
    "shape": ("mpkg:shape",), "finish": ("mpkg:finish",),
    "height": ("sdo:height", "sdo:width", "sdo:depth"),
    "width": ("sdo:width", "sdo:height", "sdo:depth"),
    "length": ("sdo:depth", "sdo:height", "sdo:width"),
    "weight": ("sdo:weight",),
}


def locate_c4(iid, name, value):
    """How the attribute's OWN FIELD is serialised in the C4 prompt.

    The question is how the field is presented, so the attribute's own key is
    examined first; the product name and the bullet points, which are
    byte-identical free text in C3 and C4, are only fallbacks.
      form 'literal' : the field is a top-level string
      form 'nested'  : the field is a nested object or an array of objects
      form 'name'    : value found only in the product name
      form 'bullets' : value found only in the bullet-point text
    Returns (form, depth, char_offset, key, also_in_free_text) or None.
    """
    prompt = PROMPTS[iid]["C4_graph_jsonld"]
    own, free = [], []
    for path, s in leaves(NODES[iid]):
        if not match_value(value, s, True):
            continue
        keys = [p for p in path if isinstance(p, str)]
        off = prompt.find(json.dumps(s, ensure_ascii=False))
        if keys[0] in OWN_KEYS[name]:
            own.append((OWN_KEYS[name].index(keys[0]), len(keys), off, keys[0]))
        elif keys[0] == "sdo:name":
            free.append((0, 1, off, "name"))
        elif keys[0] == BULLET_KEY:
            free.append((1, 2, off, "bullets"))
    if own:
        own.sort()
        _, depth, off, key = own[0]
        return ("literal" if depth == 1 else "nested", depth, off, key,
                int(bool(free)))
    if free:
        free.sort()
        _, depth, off, key = free[0]
        return key, depth, off, key, 1
    return None


def locate_c3(iid, value):
    prompt = PROMPTS[iid]["C3_kg_grounded"]
    body = prompt[len(C3_HEAD):].split("\n")
    off = len(C3_HEAD)
    best = None
    for line in body:
        is_b = line.startswith("- ")
        if match_value(value, line.split(":", 1)[1] if (":" in line and not is_b)
                       else line, True):
            cand = (is_b, off)
            if best is None or cand < best:
                best = cand
        off += len(line) + 1
    return best


ATTR = []          # one row per (item, attribute)
for iid in items:
    p3, p4 = PROMPTS[iid]["C3_kg_grounded"], PROMPTS[iid]["C4_graph_jsonld"]
    for name, value in truth[iid].items():
        l4, l3 = locate_c4(iid, name, value), locate_c3(iid, value)
        row = {"item_id": iid, "attribute": name,
               "c4_form": l4[0] if l4 else "absent",
               "c4_depth": l4[1] if l4 else "",
               "c4_offset": l4[2] if l4 else "",
               "c4_rel": round(l4[2] / len(p4), 4) if l4 else "",
               "c4_key": l4[3] if l4 else "",
               "c4_also_free_text": l4[4] if l4 else "",
               "numeric": int(name in ("height", "width", "length", "weight")),
               "c3_in_bullets": int(l3[0]) if l3 else "",
               "c3_offset": l3[1] if l3 else "",
               "c3_rel": round(l3[1] / len(p3), 4) if l3 else "",
               "c3_chars": len(p3), "c4_chars": len(p4)}
        for m in MODELS:
            for c in CONDS:
                out = gens[(m, c, iid)]["output"]
                row[f"{m}|{c}|strict"] = int(match_value(value, out, False))
                row[f"{m}|{c}|lenient"] = int(match_value(value, out, True))
        ATTR.append(row)

forms = Counter(r["c4_form"] for r in ATTR)
print("  C4 carrier form of attribute instances:", dict(forms))
print("  by attribute:")
by_attr_form = defaultdict(Counter)
for r in ATTR:
    by_attr_form[r["attribute"]][r["c4_form"]] += 1
for a in sorted(by_attr_form):
    print(f"    {a:9s}", dict(by_attr_form[a]))
RES["carrier"] = {"forms": dict(forms),
                  "by_attribute": {a: dict(c) for a, c in by_attr_form.items()}}

with open(os.path.join(OUT, "attribute_level.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(ATTR[0].keys()))
    w.writeheader()
    w.writerows(ATTR)


# ---------------------------------------------------------------------------
section("D. WHERE DOES THE C4 COVERAGE LOSS FALL?")

rng = np.random.default_rng(SEED)
item_index = {iid: k for k, iid in enumerate(items)}


def cluster_boot(rows, stat, n=N_BOOT):
    """Bootstrap over PRODUCTS, since attributes within a product are not
    independent."""
    by = defaultdict(list)
    for r in rows:
        by[r["item_id"]].append(r)
    keys = sorted(by)
    out = []
    for _ in range(n):
        pick = rng.integers(0, len(keys), len(keys))
        rs = [r for k in pick for r in by[keys[k]]]
        v = stat(rs)
        if v is not None:
            out.append(v)
    return [float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))]


def rate(rows, key):
    return float(np.mean([r[key] for r in rows])) if rows else None


def diff_stat(m, match):
    k3, k4 = f"{m}|C3_kg_grounded|{match}", f"{m}|C4_graph_jsonld|{match}"
    return lambda rs: (np.mean([r[k4] for r in rs]) - np.mean([r[k3] for r in rs])
                       if rs else None)


D_OUT = {}
for m in MODELS:
    D_OUT[m] = {}
    for match in ("strict", "lenient"):
        k2 = f"{m}|C2_flat|{match}"
        k3, k4 = f"{m}|C3_kg_grounded|{match}", f"{m}|C4_graph_jsonld|{match}"
        res = {"overall": {"n": len(ATTR), "c2": rate(ATTR, k2), "c3": rate(ATTR, k3),
                           "c4": rate(ATTR, k4),
                           "diff": rate(ATTR, k4) - rate(ATTR, k3),
                           "ci95": cluster_boot(ATTR, diff_stat(m, match), 2000)}}
        # by attribute type
        res["by_attribute"] = {}
        for a in sorted({r["attribute"] for r in ATTR}):
            rs = [r for r in ATTR if r["attribute"] == a]
            res["by_attribute"][a] = {
                "n": len(rs), "c2": rate(rs, k2), "c3": rate(rs, k3),
                "c4": rate(rs, k4), "diff": rate(rs, k4) - rate(rs, k3),
                "ci95": cluster_boot(rs, diff_stat(m, match), 2000)
                if len(rs) >= 20 else None,
                "c4_forms": dict(Counter(r["c4_form"] for r in rs))}
        # by C4 carrier form
        res["by_form"] = {}
        for f in ("literal", "nested", "name", "bullets", "absent"):
            rs = [r for r in ATTR if r["c4_form"] == f]
            if rs:
                res["by_form"][f] = {
                    "n": len(rs), "c3": rate(rs, k3), "c4": rate(rs, k4),
                    "diff": rate(rs, k4) - rate(rs, k3),
                    "ci95": cluster_boot(rs, diff_stat(m, match), 2000)}
        # share of the total loss carried by the numeric attributes
        tot = sum(r[k4] - r[k3] for r in ATTR)
        num = sum(r[k4] - r[k3] for r in ATTR if r["numeric"])
        res["loss_share"] = {"total_instances_lost_net": float(-tot),
                             "numeric_net": float(-num),
                             "numeric_share": float(num / tot) if tot else None,
                             "numeric_instances": sum(r["numeric"] for r in ATTR)}
        # non-numeric attributes only: nested vs literal fields
        res["non_numeric_by_form"] = {}
        for f in ("literal", "nested"):
            rs = [r for r in ATTR if r["c4_form"] == f and not r["numeric"]]
            res["non_numeric_by_form"][f] = {
                "n": len(rs), "c3": rate(rs, k3), "c4": rate(rs, k4),
                "diff": rate(rs, k4) - rate(rs, k3),
                "ci95": cluster_boot(rs, diff_stat(m, match), 2000),
                "attributes": dict(Counter(r["attribute"] for r in rs))}
        rs = [r for r in ATTR if r["numeric"]]
        res["numeric"] = {"n": len(rs), "c3": rate(rs, k3), "c4": rate(rs, k4),
                          "diff": rate(rs, k4) - rate(rs, k3),
                          "ci95": cluster_boot(rs, diff_stat(m, match), 2000),
                          "forms": dict(Counter(r["c4_form"] for r in rs))}
        rs = [r for r in ATTR if not r["numeric"]]
        res["non_numeric"] = {"n": len(rs), "c3": rate(rs, k3), "c4": rate(rs, k4),
                              "diff": rate(rs, k4) - rate(rs, k3),
                              "ci95": cluster_boot(rs, diff_stat(m, match), 2000)}
        # difference in differences: nested minus literal
        lit = [r for r in ATTR if r["c4_form"] == "literal"]
        nes = [r for r in ATTR if r["c4_form"] == "nested"]
        both = lit + nes

        def did(rs):
            a = [r for r in rs if r["c4_form"] == "nested"]
            b = [r for r in rs if r["c4_form"] == "literal"]
            if not a or not b:
                return None
            return ((np.mean([r[k4] for r in a]) - np.mean([r[k3] for r in a]))
                    - (np.mean([r[k4] for r in b]) - np.mean([r[k3] for r in b])))
        res["nested_minus_literal"] = {"did": float(did(both)),
                                       "ci95": cluster_boot(both, did, 5000)}
        # by position in the C4 prompt (terciles of relative offset)
        loc = [r for r in ATTR if r["c4_form"] in ("literal", "nested")]
        rel = np.array([r["c4_rel"] for r in loc], float)
        cuts = np.quantile(rel, [1 / 3, 2 / 3])
        res["by_position"] = {"cuts": [float(x) for x in cuts]}
        for name, lo, hi in (("early", -1, cuts[0]), ("middle", cuts[0], cuts[1]),
                             ("late", cuts[1], 2)):
            rs = [r for r in loc if lo < r["c4_rel"] <= hi]
            res["by_position"][name] = {
                "n": len(rs), "c3": rate(rs, k3), "c4": rate(rs, k4),
                "diff": rate(rs, k4) - rate(rs, k3),
                "ci95": cluster_boot(rs, diff_stat(m, match), 2000),
                "mean_c4_offset": float(np.mean([r["c4_offset"] for r in rs])),
                "forms": dict(Counter(r["c4_form"] for r in rs))}

        def did_pos(rs):
            a = [r for r in rs if r["c4_rel"] > cuts[1]]
            b = [r for r in rs if r["c4_rel"] <= cuts[0]]
            if not a or not b:
                return None
            return ((np.mean([r[k4] for r in a]) - np.mean([r[k3] for r in a]))
                    - (np.mean([r[k4] for r in b]) - np.mean([r[k3] for r in b])))
        res["late_minus_early"] = {"did": float(did_pos(loc)),
                                   "ci95": cluster_boot(loc, did_pos, 5000)}
        D_OUT[m][match] = res

        if match == "strict":
            print(f"\n  {m} (strict): attribute-level coverage "
                  f"C3 {res['overall']['c3']:.3f} -> C4 {res['overall']['c4']:.3f}")
            for a, v in res["by_attribute"].items():
                print(f"    {a:9s} n={v['n']:3d} C3 {v['c3']:.3f} C4 {v['c4']:.3f} "
                      f"diff {v['diff']:+.3f}  {v['c4_forms']}")
            for f, v in res["by_form"].items():
                print(f"    form {f:8s} n={v['n']:4d} C3 {v['c3']:.3f} C4 {v['c4']:.3f} "
                      f"diff {v['diff']:+.3f} CI [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}]")
            print("    loss share:", res["loss_share"])
            for f, v in res["non_numeric_by_form"].items():
                print(f"    non-numeric {f:8s} n={v['n']:4d} C3 {v['c3']:.3f} C4 {v['c4']:.3f} "
                      f"diff {v['diff']:+.3f} CI [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}] {v['attributes']}")
            for f in ("numeric", "non_numeric"):
                v = res[f]
                print(f"    {f:12s} n={v['n']:4d} C3 {v['c3']:.3f} C4 {v['c4']:.3f} "
                      f"diff {v['diff']:+.3f} CI [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}]")
            v = res["nested_minus_literal"]
            print(f"    nested minus literal: {v['did']:+.3f} "
                  f"CI [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}]")
            for p in ("early", "middle", "late"):
                v = res["by_position"][p]
                print(f"    pos {p:6s} n={v['n']:4d} C3 {v['c3']:.3f} C4 {v['c4']:.3f} "
                      f"diff {v['diff']:+.3f} CI [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}] {v['forms']}")
            v = res["late_minus_early"]
            print(f"    late minus early: {v['did']:+.3f} "
                  f"CI [{v['ci95'][0]:+.3f}, {v['ci95'][1]:+.3f}]")
RES["where_loss_falls"] = D_OUT

# Joint model: does nesting predict C4 coverage once position, attribute
# coverage under C3 and attribute class are held? Cluster-robust by product.
import statsmodels.api as sm

NUMERIC = {"height", "width", "length", "weight"}
RES["logit"] = {}
for m in MODELS:
    loc = [r for r in ATTR if r["c4_form"] in ("literal", "nested")]
    y = np.array([r[f"{m}|C4_graph_jsonld|strict"] for r in loc], float)
    X = np.column_stack([
        [1.0] * len(loc),
        [1.0 if r["c4_form"] == "nested" else 0.0 for r in loc],
        [r["c4_offset"] / 1000.0 for r in loc],
        [r[f"{m}|C3_kg_grounded|strict"] for r in loc],
        [float(r["numeric"]) for r in loc],
    ])
    groups = np.array([item_index[r["item_id"]] for r in loc])
    fit = sm.Logit(y, X).fit(disp=0, cov_type="cluster",
                             cov_kwds={"groups": groups})
    names = ["intercept", "nested", "c4_offset_per_1000_chars",
             "covered_under_c3", "numeric_attribute"]
    RES["logit"][m] = {n: {"coef": float(b), "se": float(s), "p": float(p),
                           "odds_ratio": float(np.exp(b)),
                           "or_ci95": [float(np.exp(b - 1.96 * s)),
                                       float(np.exp(b + 1.96 * s))]}
                       for n, b, s, p in zip(names, fit.params, fit.bse, fit.pvalues)}
    RES["logit"][m]["n"] = int(len(loc))
    print(f"\n  logit, {m}: C4 covered ~ nested + offset + covered under C3 + numeric")
    for n in names[1:]:
        v = RES["logit"][m][n]
        print(f"    {n:26s} OR {v['odds_ratio']:.3f} "
              f"[{v['or_ci95'][0]:.3f}, {v['or_ci95'][1]:.3f}] p={v['p']:.4f}")


# ---------------------------------------------------------------------------
section("E. DOES THE C4 PENALTY TRACK PROMPT LENGTH ACROSS PRODUCTS?")


def sc(m, c, iid, k):
    v = scores[(m, c, iid)][k]
    return float(v) if v != "" else None


def paired_d(diff):
    sd = np.std(diff, ddof=1)
    return float(np.mean(diff) / sd) if sd > 0 else 0.0


def boot_d(diff, n=N_BOOT):
    idxs = rng.integers(0, len(diff), size=(n, len(diff)))
    ds = []
    for row in idxs:
        s = diff[row]
        sd = np.std(s, ddof=1)
        ds.append(np.mean(s) / sd if sd > 0 else 0.0)
    return [float(np.percentile(ds, 2.5)), float(np.percentile(ds, 97.5))]


def test_p(diff):
    if np.allclose(diff, 0):
        return "none", 1.0
    sw = float(stats.shapiro(diff)[1]) if len(diff) >= 3 else 0.0
    if sw > 0.05:
        return "paired t", float(stats.ttest_1samp(diff, 0)[1])
    return "wilcoxon", float(stats.wilcoxon(diff)[1])


cov_items = [i for i in items if truth[i]]
RES["length"] = {}
for m in MODELS:
    d43 = np.array([sc(m, "C4_graph_jsonld", i, "coverage_strict")
                    - sc(m, "C3_kg_grounded", i, "coverage_strict") for i in cov_items])
    l4 = np.array([len(PROMPTS[i]["C4_graph_jsonld"]) for i in cov_items], float)
    l3 = np.array([len(PROMPTS[i]["C3_kg_grounded"]) for i in cov_items], float)
    extra, ratio = l4 - l3, l4 / l3
    out = {"n": len(cov_items)}
    for name, x in (("c4_chars", l4), ("extra_chars", extra), ("ratio", ratio)):
        rho, p = stats.spearmanr(x, d43)
        out[f"spearman_{name}"] = {"rho": float(rho), "p": float(p)}
    cuts = np.quantile(l4, [1 / 3, 2 / 3])
    out["terciles_c4_chars"] = {}
    for name, lo, hi in (("shortest", -1, cuts[0]), ("middle", cuts[0], cuts[1]),
                         ("longest", cuts[1], 1e9)):
        sel = (l4 > lo) & (l4 <= hi)
        dd = d43[sel]
        out["terciles_c4_chars"][name] = {
            "n": int(sel.sum()), "median_c4_chars": float(np.median(l4[sel])),
            "median_c3_chars": float(np.median(l3[sel])),
            "mean_diff": float(dd.mean()), "d": paired_d(dd), "ci95": boot_d(dd, 5000)}
    # Overlap: C4 prompts no longer than the MEDIAN C3 prompt of the sample, and
    # C4 prompts shorter than the longest third of C3 prompts.
    med3 = float(np.median(l3))
    q3 = float(np.quantile(l3, 2 / 3))
    for name, thr in (("c4_le_median_c3", med3), ("c4_le_upper_tercile_c3", q3)):
        sel = l4 <= thr
        if sel.sum() >= 8:
            dd = d43[sel]
            out[name] = {"threshold": thr, "n": int(sel.sum()),
                         "mean_diff": float(dd.mean()), "d": paired_d(dd),
                         "ci95": boot_d(dd, 5000)}
        else:
            out[name] = {"threshold": thr, "n": int(sel.sum())}
    RES["length"][m] = out
    print(f"\n  {m}: Spearman(C4-C3 coverage diff, C4 chars) rho="
          f"{out['spearman_c4_chars']['rho']:+.3f} p={out['spearman_c4_chars']['p']:.3f}; "
          f"extra chars rho={out['spearman_extra_chars']['rho']:+.3f} "
          f"p={out['spearman_extra_chars']['p']:.3f}; ratio rho="
          f"{out['spearman_ratio']['rho']:+.3f} p={out['spearman_ratio']['p']:.3f}")
    for k, v in out["terciles_c4_chars"].items():
        print(f"    {k:8s} n={v['n']} C4 median {v['median_c4_chars']:.0f} chars: "
              f"diff {v['mean_diff']:+.3f} d={v['d']:+.3f} "
              f"[{v['ci95'][0]:+.2f}, {v['ci95'][1]:+.2f}]")
    for k in ("c4_le_median_c3", "c4_le_upper_tercile_c3"):
        print(f"    {k}: {out[k]}")

# Cross-condition natural experiment: long C3 prompts vs short C4 prompts.
# A pure length account predicts that long flat prompts lose coverage too.
RES["length_within_flat"] = {}
for m in MODELS:
    l3 = np.array([len(PROMPTS[i]["C3_kg_grounded"]) for i in cov_items], float)
    l2 = np.array([len(PROMPTS[i]["C2_flat"]) for i in cov_items], float)
    c3 = np.array([sc(m, "C3_kg_grounded", i, "coverage_strict") for i in cov_items])
    c2 = np.array([sc(m, "C2_flat", i, "coverage_strict") for i in cov_items])
    c4 = np.array([sc(m, "C4_graph_jsonld", i, "coverage_strict") for i in cov_items])
    l4 = np.array([len(PROMPTS[i]["C4_graph_jsonld"]) for i in cov_items], float)
    r3, p3 = stats.spearmanr(l3, c3)
    r4, p4 = stats.spearmanr(l4, c4)
    RES["length_within_flat"][m] = {
        "spearman_c3chars_c3cov": {"rho": float(r3), "p": float(p3)},
        "spearman_c4chars_c4cov": {"rho": float(r4), "p": float(p4)}}
    print(f"  {m}: within C3, rho(prompt chars, coverage)={r3:+.3f} (p={p3:.3g}); "
          f"within C4, rho={r4:+.3f} (p={p4:.3g})")


# ---------------------------------------------------------------------------
section("F. THE OUTPUT-BUDGET ACCOUNT")

TERMINAL = tuple(".!?\"')\u201d\u2019")
RES["output"] = {}
for m in MODELS:
    RES["output"][m] = {}
    for c in CONDS:
        outs = [gens[(m, c, i)]["output"] for i in items]
        words = np.array([len(re.findall(r"\S+", o)) for o in outs])
        chars = np.array([len(o) for o in outs])
        ended = np.array([o.rstrip().endswith(TERMINAL) for o in outs])
        RES["output"][m][c] = {
            "mean_words": float(words.mean()), "median_words": float(np.median(words)),
            "p25_words": float(np.percentile(words, 25)),
            "p75_words": float(np.percentile(words, 75)),
            "max_words": int(words.max()),
            "mean_chars": float(chars.mean()), "median_chars": float(np.median(chars)),
            "share_ending_on_terminal_punctuation": float(ended.mean()),
            "share_under_30_words": float((words < 30).mean()),
            "share_json_like": float(np.mean([bool(re.search(
                r'\{|"@|sdo:|mpkg:|skos:', o)) for o in outs]))}
        v = RES["output"][m][c]
        print(f"  {m:13s} {c:16s} words mean {v['mean_words']:6.1f} median "
              f"{v['median_words']:6.1f} IQR [{v['p25_words']:.0f}, {v['p75_words']:.0f}] "
              f"ends-on-terminal {v['share_ending_on_terminal_punctuation']:.3f} "
              f"<30 words {v['share_under_30_words']:.3f}")

# Coverage penalty with output length held: (i) regress the paired coverage
# difference on the paired word difference; the intercept is the penalty at
# zero change in length. (ii) Restrict to pairs where C4 is at least as long.
RES["length_held"] = {}
for m in MODELS:
    dcov = np.array([sc(m, "C4_graph_jsonld", i, "coverage_strict")
                     - sc(m, "C3_kg_grounded", i, "coverage_strict") for i in cov_items])
    dw = np.array([sc(m, "C4_graph_jsonld", i, "output_words")
                   - sc(m, "C3_kg_grounded", i, "output_words") for i in cov_items])
    X = sm.add_constant(dw)
    fit = sm.OLS(dcov, X).fit(cov_type="HC3")
    sel = dw >= 0
    dd = dcov[sel]
    tname, p = test_p(dd)
    RES["length_held"][m] = {
        "ols_intercept": float(fit.params[0]),
        "ols_intercept_ci95": [float(x) for x in fit.conf_int()[0]],
        "ols_intercept_p": float(fit.pvalues[0]),
        "ols_slope_per_word": float(fit.params[1]),
        "ols_slope_p": float(fit.pvalues[1]), "r2": float(fit.rsquared),
        "raw_mean_diff": float(dcov.mean()),
        "c4_at_least_as_long": {"n": int(sel.sum()), "mean_diff": float(dd.mean()),
                                "d": paired_d(dd), "ci95": boot_d(dd, 5000),
                                "test": tname, "p": p}}
    v = RES["length_held"][m]
    print(f"  {m}: raw diff {v['raw_mean_diff']:+.4f}; intercept at zero length change "
          f"{v['ols_intercept']:+.4f} [{v['ols_intercept_ci95'][0]:+.4f}, "
          f"{v['ols_intercept_ci95'][1]:+.4f}] p={v['ols_intercept_p']:.2g}; "
          f"slope {v['ols_slope_per_word']:+.5f}/word; R2 {v['r2']:.3f}")
    w = v["c4_at_least_as_long"]
    print(f"     pairs with C4 output >= C3 output: n={w['n']} diff {w['mean_diff']:+.4f} "
          f"d={w['d']:+.3f} [{w['ci95'][0]:+.2f}, {w['ci95'][1]:+.2f}] p={w['p']:.2g}")

# Covered attributes per 100 words, a density view.
RES["density"] = {}
for m in MODELS:
    RES["density"][m] = {}
    for c in CONDS[1:]:
        nc = sum(float(scores[(m, c, i)]["n_covered_strict"]) for i in cov_items)
        nw = sum(float(scores[(m, c, i)]["output_words"]) for i in cov_items)
        RES["density"][m][c] = 100 * nc / nw
    print(f"  {m}: covered attributes per 100 words",
          {c: round(v, 3) for c, v in RES["density"][m].items()})


# ---------------------------------------------------------------------------
section("G. PER-CATEGORY GROUNDING EFFECT, PREREGISTERED n >= 10 RULE")

cat_of = {i: linked.get(i, "Unknown") for i in items}
cat_n = Counter(cat_of.values())
usable = sorted(c for c, n in cat_n.items() if n >= 10 and c != "Unknown")
other = sorted(i for i in items if cat_of[i] not in usable)
print(f"  categories with >= 10 products: {len(usable)}; pooled 'other': {len(other)} "
      f"products from {len(set(cat_of[i] for i in other))} labels")
RES["per_category"] = {"rule": "categories with fewer than ten products and the "
                               "Unknown label pooled into 'other' (amendment 002)",
                       "n_categories": len(usable), "n_other": len(other),
                       "other_labels": dict(Counter(cat_of[i] for i in other)),
                       "family_size": len(usable), "models": {}}
for m in MODELS:
    res = {}
    for cat in usable + ["other"]:
        its = other if cat == "other" else [i for i in items if cat_of[i] == cat]
        its = [i for i in its if truth[i]]
        dd = np.array([sc(m, "C2_flat", i, "coverage_strict")
                       - sc(m, "C1_prompt_only", i, "coverage_strict") for i in its])
        tname, p = test_p(dd)
        res[cat] = {"n": len(dd), "mean_diff": float(dd.mean()), "d": paired_d(dd),
                    "ci95": boot_d(dd), "test": tname, "p": p}
    for cat in usable:
        res[cat]["p_bonferroni_categories"] = min(1.0, res[cat]["p"] * len(usable))
        res[cat]["significant_corrected"] = bool(res[cat]["p"] * len(usable) < 0.05)
    RES["per_category"]["models"][m] = res
    print(f"\n  {m}")
    for cat in sorted(res, key=lambda c: -res[c]["d"]):
        v = res[cat]
        print(f"    {cat:30s} n={v['n']:3d} d={v['d']:6.3f} "
              f"[{v['ci95'][0]:5.2f}, {v['ci95'][1]:5.2f}] "
              f"p_bonf={v.get('p_bonferroni_categories', float('nan')):.2e} {v['test']}")


# ---------------------------------------------------------------------------
section("H. PAIRING INTEGRITY, BOUNDS AND POWER")

img = Counter(sample[i].get("main_image_id") for i in items)
shared = {k: [i for i in items if sample[i].get("main_image_id") == k]
          for k, v in img.items() if v > 1}
complete = all((m, c, i) in gens for m in MODELS for c in CONDS for i in items)
print(f"  distinct images: {len(img)} for {len(items)} products; shared: {shared}")
print(f"  every product present in all four conditions for both models: {complete}")
RES["pairing"] = {"distinct_images": len(img), "products": len(items),
                  "shared_images": shared,
                  "every_product_in_every_condition_and_model": complete}

from statsmodels.stats.power import TTestPower
tp = TTestPower()
RES["power"] = {}
for n in (400, 62):
    RES["power"][str(n)] = {
        f"alpha_0.05_over_{k}": float(tp.solve_power(nobs=n, alpha=0.05 / k,
                                                     power=0.80,
                                                     alternative="two-sided"))
        for k in (1, 3, 6)}
    print(f"  minimum detectable d at 80% power, n={n}:",
          {k: round(v, 3) for k, v in RES["power"][str(n)].items()})
RES["power"]["power_at_n400_alpha_over_6"] = {
    f"d={d}": float(tp.solve_power(effect_size=d, nobs=400, alpha=0.05 / 6,
                                   alternative="two-sided")) for d in (0.15, 0.2)}

man = json.load(open(P("results_manifest.json")))
b = {"strict": 0.0, "lenient": 0.0}
for k, r in man["contrasts_full"].items():
    if "|C3_kg_grounded_vs_C2_flat|" not in k:
        continue
    which = "lenient" if k.endswith("_lenient") else "strict"
    b[which] = max(b[which], abs(r["ci95"][0]), abs(r["ci95"][1]))
RES["normalisation_bound"] = b
print("  largest |CI limit| in the C3-vs-C2 contrast:", {k: round(v, 3) for k, v in b.items()})

RES["inputs"] = {f: sha(P(f)) for f in ("scores.csv", "sample_400.json",
                                        "mpkg-kg.ttl", "linked_asins.json")}
RES["seed"] = SEED
json.dump(RES, open(os.path.join(OUT, "reviewer_analyses.json"), "w"), indent=2,
          default=str)
print("\n  written: reviewer_analyses.json, attribute_level.csv")
