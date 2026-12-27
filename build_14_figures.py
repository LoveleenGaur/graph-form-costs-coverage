"""
Phase 6b: regenerate all figures for the revised manuscript.

Grayscale, 600 dpi TIFF (LZW) for submission plus PNG for the Word file.
Every plotted value is read from results_manifest.json, scores.csv or
reviewer_analyses.json; nothing is typed by hand.

Usage: python build_14_figures.py <data_dir> <analysis_dir> <out_dir>
"""
import csv
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

DATA, AN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
man = json.load(open(os.path.join(DATA, "results_manifest.json")))
rev = json.load(open(os.path.join(AN, "reviewer_analyses.json")))
rows = list(csv.DictReader(open(os.path.join(DATA, "scores.csv"))))

MODELS = [("smolvlm-500m", "SmolVLM-500M"), ("qwen2vl-2b", "Qwen2-VL-2B")]
CONDS = [("C1_prompt_only", "C1\nprompt only"), ("C2_flat", "C2\nflat"),
         ("C3_kg_grounded", "C3\nnormalized"), ("C4_graph_jsonld", "C4\ngraph")]
LIGHT, DARK = "#a6a6a6", "#3b3b3b"

plt.rcParams.update({"font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.linewidth": 0.8,
                     "font.family": "DejaVu Sans"})


def mean(m, c, k):
    v = [float(r[k]) for r in rows if r["model"] == m and r["condition"] == c
         and r[k] != ""]
    return float(np.mean(v))


def save(fig, name):
    png = os.path.join(OUT, name + ".png")
    fig.savefig(png, dpi=600, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    im = Image.open(png).convert("RGB")
    im.save(os.path.join(OUT, name + ".tif"), dpi=(600, 600),
            compression="tiff_lzw")
    # lighter PNG for embedding in the Word file
    w, h = im.size
    im.resize((w // 2, h // 2), Image.LANCZOS).save(png, dpi=(300, 300))
    print("  wrote", name, im.size)


# ---- Figure 1: condition means -------------------------------------------
fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.1))
for ax, (key, title) in zip(axes, (("coverage_strict", "Attribute coverage"),
                                   ("contradiction_rate_strict",
                                    "Contradiction rate"))):
    x = np.arange(len(CONDS))
    for j, (m, lab) in enumerate(MODELS):
        vals = [mean(m, c, key) for c, _ in CONDS]
        ax.bar(x + (j - 0.5) * 0.38, vals, 0.38, label=lab,
               color=LIGHT if j == 0 else DARK, edgecolor="black",
               linewidth=0.6, hatch=None if j == 0 else "..")
    ax.set_xticks(x)
    ax.set_xticklabels([l for _, l in CONDS])
    ax.set_title(title, fontsize=10)
    ax.set_ylabel("proportion")
    ax.yaxis.grid(True, color="#dddddd", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_ylim(0, 0.68)
axes[0].legend(frameon=False, loc="upper left", fontsize=8)
fig.tight_layout()
save(fig, "fig1_condition_means")

# ---- Figure 2: contrast effects ------------------------------------------
CONTR = [("C2_flat_vs_C1_prompt_only", "C2 vs C1"),
         ("C3_kg_grounded_vs_C2_flat", "C3 vs C2"),
         ("C4_graph_jsonld_vs_C3_kg_grounded", "C4 vs C3")]
fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.0), sharey=True)
ypos, ylab = [], []
y = 0
for c, cl in CONTR:
    for m, ml in MODELS:
        ypos.append(y)
        ylab.append(f"{cl}  {ml}")
        y -= 1
    y -= 0.6
for ax, (key, title) in zip(axes, (("coverage_strict", "Attribute coverage"),
                                   ("contradiction_rate_strict",
                                    "Contradiction rate"))):
    k = 0
    for c, cl in CONTR:
        for j, (m, ml) in enumerate(MODELS):
            r = man["contrasts_full"][f"{m}|{c}|{key}"]
            ax.errorbar(r["d"], ypos[k],
                        xerr=[[r["d"] - r["ci95"][0]], [r["ci95"][1] - r["d"]]],
                        fmt="o" if j == 0 else "s", color="black",
                        mfc="black" if j == 0 else "white", ms=5, capsize=3,
                        lw=1)
            k += 1
    ax.axvline(0, color="#555555", lw=0.8, ls="--")
    ax.set_title(title, fontsize=10)
    ax.set_xlabel("Cohen's d (95% CI)")
    ax.xaxis.grid(True, color="#dddddd", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_xlim(-0.6, 1.35)
axes[0].set_yticks(ypos)
axes[0].set_yticklabels(ylab)
axes[0].tick_params(axis="y", length=0)
axes[1].tick_params(axis="y", length=0)
fig.tight_layout()
save(fig, "fig2_contrast_effects")

# ---- Figure 3: prompt length against coverage ----------------------------
med = rev["prompt_rebuild"]["median_chars"]
fig, ax = plt.subplots(figsize=(4.6, 3.1))
OFF = {"C1_prompt_only": (6, 4), "C2_flat": (-16, 6), "C3_kg_grounded": (8, 4),
       "C4_graph_jsonld": (6, 5)}
for j, (m, lab) in enumerate(MODELS):
    xs = [med[c] for c, _ in CONDS]
    ys = [mean(m, c, "coverage_strict") for c, _ in CONDS]
    ax.plot(xs, ys, "-o" if j == 0 else "--s", color="black",
            mfc="black" if j == 0 else "white", ms=5, lw=1, label=lab)
    for (c, _), xv, yv in zip(CONDS, xs, ys):
        ax.annotate(c[:2], (xv, yv), textcoords="offset points",
                    xytext=OFF[c], fontsize=7.5)
ax.set_xlabel("median prompt length (characters)")
ax.set_ylabel("attribute coverage")
ax.grid(True, color="#dddddd", linewidth=0.6)
ax.set_axisbelow(True)
ax.legend(frameon=False, loc="lower right", fontsize=8)
fig.tight_layout()
save(fig, "fig3_prompt_length")

# ---- Figure 4: where the C4 loss falls (attribute level) -----------------
GROUPS = [("numeric", "Dimensions and weight\n(nested typed objects)"),
          ("nn_nested", "Descriptive, field nested\n(brand, normalized color/material)"),
          ("nn_literal", "Descriptive, top-level string\n(style, shape, finish, raw values)")]
fig, axes = plt.subplots(1, 2, figsize=(7.0, 2.6), sharey=True)
for ax, (m, lab) in zip(axes, MODELS):
    S = rev["where_loss_falls"][m]["strict"]
    data = {"numeric": S["numeric"],
            "nn_nested": S["non_numeric_by_form"]["nested"],
            "nn_literal": S["non_numeric_by_form"]["literal"]}
    for i, (g, gl) in enumerate(GROUPS):
        d = data[g]
        yy = -i
        ax.plot([d["c4"], d["c3"]], [yy, yy], color="black", lw=1)
        ax.plot(d["c3"], yy, "o", color="black", mfc="white", ms=6,
                label="C3 flat" if i == 0 else None)
        ax.plot(d["c4"], yy, "o", color="black", mfc="black", ms=6,
                label="C4 JSON-LD" if i == 0 else None)
        ax.annotate(f"{d['diff']:+.3f}".replace("-", "\u2212"), ((d["c3"] + d["c4"]) / 2, yy),
                    textcoords="offset points", xytext=(0, 7), ha="center",
                    fontsize=7.5)
    ax.set_title(lab, fontsize=10)
    ax.set_xlabel("attribute-level coverage")
    ax.set_xlim(0, 1.0)
    ax.set_ylim(-2.6, 0.7)
    ax.xaxis.grid(True, color="#dddddd", linewidth=0.6)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
axes[0].set_yticks([0, -1, -2])
axes[0].set_yticklabels([gl for _, gl in GROUPS], fontsize=8)
axes[0].legend(frameon=False, loc="upper right", fontsize=8)
fig.tight_layout()
save(fig, "fig4_attribute_loss")

# ---- Figure 5: grounding effect by category ------------------------------
PC = rev["per_category"]["models"]
cats = [c for c in PC["smolvlm-500m"] if c != "other"]
cats.sort(key=lambda c: PC["smolvlm-500m"][c]["d"])
cats = ["other"] + cats
fig, ax = plt.subplots(figsize=(6.6, 3.9))
yy = np.arange(len(cats))
for j, (m, lab) in enumerate(MODELS):
    ds = [PC[m][c]["d"] for c in cats]
    lo = [PC[m][c]["d"] - PC[m][c]["ci95"][0] for c in cats]
    hi = [PC[m][c]["ci95"][1] - PC[m][c]["d"] for c in cats]
    ax.errorbar(ds, yy + (0.5 - j) * 0.30, xerr=[lo, hi], fmt="o" if j == 0 else "s",
                color="black", mfc="black" if j == 0 else "white", ms=5, capsize=3,
                lw=1, label=lab)
for k in range(len(cats)):
    if k % 2 == 0:
        ax.axhspan(k - 0.5, k + 0.5, color="#f2f2f2", zorder=0)
ax.set_ylim(-0.5, len(cats) - 0.5)
labels = []
for c in cats:
    n = PC["smolvlm-500m"][c]["n"]
    labels.append(f"Pooled smaller categories (n={n})" if c == "other"
                  else f"{c} (n={n})")
ax.set_yticks(yy)
ax.set_yticklabels(labels, fontsize=8)
ax.axvline(0, color="#555555", lw=0.8, ls="--")
ax.set_xlabel("Cohen's d, grounding effect on coverage (C2 vs C1), 95% CI")
ax.xaxis.grid(True, color="#dddddd", linewidth=0.6)
ax.set_axisbelow(True)
ax.legend(frameon=False, loc="lower right", fontsize=8)
fig.tight_layout()
save(fig, "fig5_category_variation")
