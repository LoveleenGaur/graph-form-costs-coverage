# Graph Form Costs Coverage in Grounded Vision-Language Generation

Reproducibility package for the article **Graph Form Costs Coverage in Grounded
Vision-Language Generation** (International Journal of Intelligent Information
Technologies, IGI Global, in press).

Everything needed to reproduce the reported figures is here: the ontology, the
populated graph, the sample, every generation, every score, all analysis code,
and the protocol with its amendments.

---

## Start here

**Current protocol: `PROTOCOL_v1.9.md`, plus `PROTOCOL_amendment_011.md`.**
Versions v1.0 to v1.8 are retained unmodified so the amendment history is
auditable. Do not read an earlier version as current. Amendments 001 to 010
were written before the data they affected existed. Amendment 011 records the
post hoc analyses added during peer review and was written after all results
were known.

**Every figure in the paper comes from `results_manifest.json` or
`reviewer_analyses.json`.** Each records a SHA-256 prefix of its input files,
so any number can be traced to the data that produced it.

**Some scripts are superseded.** They are kept because the protocol describes
their defects, and a reader checking those accounts needs the code. The table
below says which to run.

---

## Which script to run

| Step | Run this | Superseded, do not run |
|---|---|---|
| Data availability | `probe_00_data_availability.py` | |
| Schema and linkage | `probe_01`, `probe_02`, `probe_03` | |
| Vocabulary terms | `probe_04_vocabulary_terms.py` | |
| Build ontology | `build_01_ontology.py` | |
| Reason over ontology | `build_03_reasoning_repair.py` | `build_02_evaluate_ontology.py` |
| Verify bundle | `verify_integrity.py` | |
| Competency queries | `build_04_competency_queries.py` | |
| Draw sample | `build_05_sample.py` | |
| Populate graph | `build_06_populate.py` | |
| Attach reviews | `build_07_reviews.py` | |
| Normalise | `build_08b_normalise_fixed.py` | `build_08_normalise.py` |
| Fetch images | `build_09_images.py` | |
| Generate | `build_10d_generate.py` (see Known limitations) | `build_10_generate.py`, `build_10b_generate.py`, `build_10c_generate.py` |
| Score | `build_11b_score.py` | `build_11_score.py` |
| Analyse | `build_12_analyse.py` | |
| RQ3 recovery | `analyse_rq3_recovery.py` | |
| RQ4 salience | `analyse_rq4_salience.py` | |
| Analyses added in review | `build_13_reviewer_analyses.py` | |
| Figures 1 to 5 | `build_14_figures.py` | |

The last two steps need no GPU and no new generations:

```
python build_13_reviewer_analyses.py . .
python build_14_figures.py . . figures
```

`build_13` writes `reviewer_analyses.json` and `attribute_level.csv`. It first
rebuilds all 3,200 prompts and re-scores all 3,200 generations, and reports any
mismatch with the deposited record (there are none).

### Why each superseded script exists

- `build_02_evaluate_ontology.py` dereferenced `owl:imports` directly, which
  fails because `https://schema.org/` serves HTML. `build_03` resolves imports
  locally.
- `build_08_normalise.py` produced an IRI collision: its slug function stripped
  all non-ASCII characters, so every Hebrew, Chinese, Arabic and Korean colour
  term collapsed into one concept with an empty slug. Its translation table
  also covered European languages only, leaving 48.5% of colour values
  unmapped. `build_08b` fixes both.
- `build_10_generate.py` built a C3 prompt that omitted attributes C2 supplied,
  confounding the central contrast (amendment 005). `build_10b` added a
  preflight check. `build_10c` fixes the material fallback the preflight then
  exposed, and adds the Phi-3.5-Vision loading workarounds. `build_10d` adds
  the fourth condition, C4 (amendment 010).
- `build_11_score.py` mislabelled its factuality metric and miscounted the
  reasoning-recovery population as 42 rather than 15. `build_11b` renames the
  metric, adds a contradiction rate, and corrects the population.

### Diagnostics that informed protocol amendments

`inspect_sample_fields.py`, `audit_coverage.py`, `audit_normalisation.py`,
`check_prompt_difference.py`, `diagnose_preflight.py`,
`check_analysis_grouping.py` and its `_v2` and `_v3` variants,
`check_rq4_depth.py`, `check_rq2_feasibility.py`.

The three grouping-check versions are all retained. The first two failed their
preregistered criteria and amendment 002 documents that search; a reader
checking that account needs the code that produced both failures.

---

---

## Environment

Python 3.13. Google Colab, NVIDIA T4.

```
pip install rdflib owlready2 scipy numpy statsmodels transformers accelerate
apt-get install default-jre    # HermiT requires Java
```

`transformers` 5.15.1 was used throughout. This matters: Phi-3.5-Vision cannot
run under it (see below), and pinning an older version would change the
environment for the two models that did run.

---

## Data

None is included; all three sources are public.

- **Amazon Berkeley Objects**, CC BY 4.0. Listings and small-image archives.
  Attribution required to Amazon.com and the dataset authors.
- **Amazon Reviews 2023**, McAuley Lab, via Hugging Face.
- **WDC Products** was obtained but is not used: the study it supported was
  withdrawn (amendment 006).

`abo-listings.tar` (87 MB), `abo-images-small.tar` (3.25 GB) and
`asin2category.json` (1.25 GB) are re-downloadable and not deposited. The
derived artifacts are.

---

---

## What the study found

3,200 generations: two models (SmolVLM-500M, Qwen2-VL-2B), four conditions,
400 products.

Grounding a vision-language model in product data raises attribute coverage
(d = 0.885 for SmolVLM-500M, 1.163 for Qwen2-VL-2B) and reduces contradictions
against the product record (d = −0.329 and −0.388).

Replacing the flat metadata record with ontology-normalized values in the same
flat layout changes nothing measurable. Every interval lies within ±0.17 under
strict matching and within ±0.20 under lenient matching.

Serializing the same facts as a JSON-LD graph lowers coverage in both models
(d = −0.391 and −0.272). In the post hoc attribute-level analysis, dimensions
and weight, which JSON-LD writes as nested typed objects, carry 77% of the net
loss for SmolVLM-500M and 72% for Qwen2-VL-2B. Nesting, markup and prompt
length change together in the JSON-LD form, so the cost is attributed to the
serialization as a whole and not to graph structure in itself.

---

## What was not run, and why

- **Phi-3.5-Vision** could not be executed. Its distributed implementation does
  not inherit from `GenerationMixin` and exposes no `generate` method under
  transformers 5.15.1 (amendment 007). Three earlier obstacles were worked
  around; this one was fatal.
- **The entity-resolution study (RQ2)** was withdrawn before any experiment was
  built, because the proposed mechanism had no purchase on the WDC benchmark
  (amendment 006).
- **H4**, on reasoning-recovered attributes, is reported as untestable by this
  design. The flat condition retains the fabric-type string from which the
  material is derived, so both conditions share the word (amendment 008).
- **RQ4** was reduced from a user-profile design to item-level analysis before
  any generation run, because only 20 users reviewed three or more sampled
  products (amendment 004).

---

## Known limitations of the artifacts

- The `w3id.org/mpkg` namespace redirect is not yet registered. Until it is,
  the ontology IRIs do not resolve.
- The OOPS! pitfall scan was not completed through the REST API. The ontology
  is provided as `mpkg-ontology-for-oops.rdf` for manual submission.
- The colour translation table in `colour_mapping.md` is author-supplied and
  has not been verified by native speakers of Chinese, Japanese, Korean, Arabic
  or Hebrew.
- Generations tagged `prompt_build: build_10` or `build_10b` in condition
  `C3_kg_grounded` were produced by superseded prompt builders. They remain in
  the record and the analysis excludes them by tag.
- The copy of `build_10d_generate.py` deposited here predates the last fix to
  the C4 builder: it omits the raw-material fallback for 17 products, so it
  does not reproduce 34 of the 3,200 recorded prompts. The logic that ran is
  reproduced in `build_13_reviewer_analyses.py`, which rebuilds every prompt
  and matches the recorded prompt length for all 3,200 generations
  (amendment 011, item 6).
- The C4 and C3 prompts do not overlap in length, so nesting and prompt length
  are not separated. A length-matched control has not been run.

---

---

## License

Code: MIT. Derived artifacts: CC BY 4.0, consistent with the license of
Amazon Berkeley Objects.

---

## Citation

Jijith, N. K., Gaur, L., Meenakshi, R., Arya, V., Raman, R., & Gupta, B. B.
(in press). Graph Form Costs Coverage in Grounded Vision-Language Generation.
*International Journal of Intelligent Information Technologies*.

Prior work establishing the premise: Jijith, N. K., Gaur, L., Meenakshi, R.,
Arya, V., & Raman, R. (2026). Grounding vs Prompt Engineering for
Compute-Constrained Vision-Language Models in AI Product Demos. *International
Journal of Software Science and Computational Intelligence, 18*.
