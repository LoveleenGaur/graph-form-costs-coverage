# Protocol amendment 011 (v2.0)

| # | Date | Sections | Change | Reason |
|---|---|---|---|---|
| 011 | 2026-12-21 | 9, 13 | Post hoc analyses added at reviewers' request; per-category rule corrected; multiplicity rule restated | Peer review of the submitted manuscript |

## Amendment 011, detail

This amendment was written AFTER all results were known. Nothing in it is
confirmatory. No generation was rerun; every analysis uses the 3,200 deposited
generations. Script: `build_13_reviewer_analyses.py`. Outputs:
`reviewer_analyses.json`, `attribute_level.csv`. Figures: `build_14_figures.py`.

**1. Multiplicity rule, restated.** Sections 9 and 13 say Bonferroni across
three pairwise contrasts. Since amendment 010 added C4, `build_12_analyse.py`
has multiplied every p-value by six, the number of pairwise contrasts among four
conditions, per model and per metric. The manuscript now states six. Minimum
detectable effect at 80% power under alpha = 0.05/6: d = 0.175 at n = 400 and
d = 0.455 at n = 62 (previously quoted as 0.16 and 0.42 under alpha = 0.05/3).

**2. Per-category rule, corrected.** Amendment 002 pools categories with fewer
than ten products. `build_12_analyse.py` applied the threshold to scored rows
(`n >= 10 * len(CONTRASTS)`), which admitted Office Products at n = 9.
`build_13` applies it to products: eight categories are reported and 44
products are pooled. P-values are Bonferroni-corrected across the eight
categories. `build_12` and its manifest are retained unchanged.

**3. Where the C4 coverage loss falls (post hoc).** Prompts are rebuilt and
checked against the recorded `prompt_chars` (0 mismatches of 3,200). Coverage
is re-scored per attribute and checked against `scores.csv` (0 disagreements).
Each attribute value is classified by how its own field is serialised in C4
(top-level string or nested object), and the C4-minus-C3 coverage difference is
reported by attribute type, by form, and by position, with bootstrap intervals
resampling products, plus a logistic regression clustered by product.

**4. Prompt length and output limit (post hoc).** Correlation of the paired
coverage difference with C4 prompt length; effect by thirds of prompt length;
share of outputs ending on sentence-final punctuation; output-length
distributions; coverage difference adjusted for the difference in output words.

**5. Pairing integrity.** 398 distinct images for 400 products. Shared image
identifiers: `81I0lfaf-HL` (B07VCHKQ9F, B07VGPTSX9; two sizes of one slipper)
and `61OnkGVhMWL` (B084HYDTVR, B089L9KLHZ; unrelated products, a source-data
error). Every product appears in all four conditions for both models.

**6. Builder provenance.** The copy of `build_10d_generate.py` in the working
folder emits the raw material string in C4 only when it is absent from
`fabric | asserted_mat`. Recorded prompt lengths are reproduced exactly only
when the raw string is emitted whenever the normalised labels do not carry it
verbatim, which is the fallback the preflight required before the C4 run (17
products affected). The deposited builder must be the version that ran;
`build_13` contains the as-run logic.

**What this does not resolve.** The C4 and C3 prompts do not overlap in length
(one of 400 C4 prompts is as short as the median C3 prompt), so length and
nesting are not separated. A length-matched control (C3 padded to C4 length;
C4 reduced toward C3 length) remains to be run.
