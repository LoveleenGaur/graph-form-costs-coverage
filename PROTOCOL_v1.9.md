# Study Protocol v1.9

**Title (working):** An Ontology-Grounded Multimodal Product Knowledge Graph for
Content Generation in Direct Selling: Structured versus Flat Grounding in
Compute-Constrained Vision-Language Models

**Target venue:** International Journal on Semantic Web and Information Systems (IJSWIS)

**Frozen:** 29 August 2026, prior to any experimental result.
**Amended:** 30 August - 1 September 2026 (amendments 001-010, logged in section 14).
**v1.0 is retained unmodified** in the repository. This file supersedes it for
execution; both are deposited.

**Status of this document.** Everything below was specified before any model was
run and before any outcome was observed. All figures cited as dataset facts come
from the four availability probes run on 29 August 2026 (`probe_report.json`,
`probe_report_01.json`, `probe_report_02.json`, `probe_report_03.json`), which are
deposited alongside this file. Any deviation from this protocol must be recorded
in the amendment log at the end, with its date and reason, and must be disclosed
in the manuscript.

---

## 1. Research questions

The prior study in this line established that supplying product metadata to a
small vision-language model improves generated product-demonstration content
relative to prompt engineering alone. That result concerned the *presence* of
grounding. It said nothing about its *structure*.

**RQ1 (NARROWED by amendment 009).** Does ontology-derived attribute
normalisation, applied within a flat serialisation, outperform raw metadata
grounding for product-demonstration content generation by compute-constrained
vision-language models?

The original wording asked whether "ontologically structured" grounding
outperforms flat grounding. The design does not test that: both grounded
conditions serialise to flat key-value text. See amendment 009.

**RQ2. WITHDRAWN by amendment 006 (31 August 2026), before any RQ2 experiment
was built.** The question was whether an ontology-mediated representation
improves product entity resolution across heterogeneous e-commerce schemas.
Feasibility testing showed the proposed mechanism has no purchase on the
benchmark data. See amendment 006. CQ15 is reported as unmet in consequence.

**RQ3.** Does reasoning over the ontology recover product attributes that are
absent from the raw metadata record, and does that recovery translate into
measurable gains in generated content?

**RQ4 (secondary, exploratory).** Can attribute salience derived from customer
review text be used to adapt generated content, evaluated offline?

## 2. Hypotheses

Each hypothesis states the direction expected and the observation that would
falsify it. Null results are reported with the same prominence as positive ones.

- **H1 (NARROWED by amendment 009).** Ontology-derived normalised grounding
  yields higher attribute coverage than raw metadata grounding, at matched
  output length. This tests normalisation, not structure.
  *Falsified if* the paired contrast is non-significant after correction, or if
  the effect is negative.

- **H2 (NARROWED by amendment 009).** Ontology-derived normalised grounding
  yields a lower contradiction rate than raw metadata grounding.
  *Falsified if* non-significant after correction, or negative.

- **H3. WITHDRAWN by amendment 006**, with RQ2. No entity-resolution experiment
  was run and no result is reported. The hypothesis and its falsification
  condition are retained here so the record shows what was planned and
  abandoned.

- **H4 (UNTESTABLE by this design as of amendment 008; previously exploratory
  per amendment 003).** Attributes
  recovered by reasoning but absent from the raw record appear in generated text
  at a rate above zero, and their inclusion is associated with higher attribute
  coverage.

  H4 is **no longer a confirmatory hypothesis**. The recovery population is 15
  products of 400 (3.75%), measured after population and before any generation
  run. At n = 15 a paired test at alpha 0.05 has 80% power only for d = 0.78 or
  larger, and 19% power at d = 0.30. Reporting a null at that power would be
  uninformative, and reporting a significant result would be fragile.

  H4 is therefore reported **descriptively**: the recovery count, the rate at
  which recovered attributes appear in C3 output, and the subgroup size, with
  no inferential claim and no p-value. It is excluded from the multiplicity
  correction in section 9 because no confirmatory test is performed on it.

No hypothesis is stated for RQ4. It is exploratory and reported as such.

## 3. Datasets

All three are public. Provenance, size, and license were verified on 29 August 2026.

### 3.1 Amazon Berkeley Objects (ABO)

- Source: `https://amazon-berkeley-objects.s3.amazonaws.com/archives/abo-listings.tar` (87.5 MB) and `abo-images-small.tar` (3.25 GB)
- License: CC BY 4.0. Attribution required to Amazon.com for the data, and to
  Guillaumin, Dideriksen, Deng, Arora (Amazon.com), Collins and Malik (UC Berkeley)
  for the dataset construction. This attribution goes in the manuscript.
- Verified contents: 16 shards, 147,702 records, 145,615 unique `item_id` values,
  576 distinct `product_type` values.
- Field fill rates (whole corpus): `item_id`, `item_name`, `product_type`,
  `country`, `marketplace`, `domain_name` 100%; `brand` 99.96%; `main_image_id`
  99.61%; `node` 95.29%; `other_image_id` 93.42%; `bullet_point` 89.08%;
  `item_keywords` 85.83%; `model_number` 84.01%; `color` 78.66%; `item_weight`
  71.90%; `model_name` 55.23%; `material` 36.28%; `item_dimensions` 29.34%;
  `style` 29.24%; `color_code` 12.35%; `product_description` 2.87%.
- Consequence: textual grounding derives from bullet points and structured
  attributes. Prose descriptions exist for under 3% of records and are therefore
  not a usable grounding source. This is stated in the manuscript.

### 3.2 Amazon Reviews 2023

- Source: Hugging Face `McAuley-Lab/Amazon-Reviews-2023`, 912 files.
- Used files: `asin2category.json` (1.25 GB, 35,393,189 keys) and selected
  `raw/review_categories/*.jsonl`.
- Review record fields: `rating`, `title`, `text`, `images`, `asin`,
  `parent_asin`, `user_id`, `timestamp`, `helpful_vote`, `verified_purchase`.

### 3.3 WDC Products

- Source: `https://data.dws.informatik.uni-mannheim.de/largescaleproductcorpus/data/`
- 2022 benchmark: `20pair.zip`, `50pair.zip`, `80pair.zip`, corresponding `multi`
  variants, `val_pair.zip`, `val_multi.zip`.
- 2020 v2 benchmark: labeled training sets for computers, cameras, watches, shoes.
- Gold-standard match labels ship with the benchmark. No labels are created by
  the authors for RQ2, and none are needed.

### 3.4 Vocabularies reused

- `schema.org/Product` (verified reachable)
- GoodRelations, `http://purl.org/goodrelations/v1` (verified, RDF/XML, 186,700 bytes)

GS1 Web Vocabulary returned HTTP 403 on 29 August 2026 and is therefore **not**
used and **not** claimed. If it becomes dereferenceable before submission, adding
it requires a protocol amendment.

## 4. Record deduplication

ABO contains 145,615 unique `item_id` values across 147,702 records: 1,932 ids
occur more than once (1,794 twice, 125 three times, 9 four times, 4 five times),
accounting for 2,087 extra records.

Diagnosis: duplicate groups differ on `domain_name` (1,932 of 1,932 groups),
`country` (1,859), `item_name` (1,765), `main_image_id` (694), `marketplace` (143),
and `product_type` (89). These are marketplace and locale variants of one product.

Because `main_image_id` differs in 694 groups, variants are not visually identical
and would leak near-duplicate items across experimental conditions if retained.

**Rule, applied before sampling and applied identically everywhere:**

1. Retain the record with `country == "US"` and `domain_name == "amazon.com"`.
2. If absent, retain the record with `country == "US"` and any domain, preferring
   the lexicographically first domain.
3. If still absent, retain the record with the most `en_US`-tagged
   `bullet_point` entries.
4. If still tied, retain the lexicographically first `domain_name`.

The count discarded at each step is reported.

## 5. Sampling design

### 5.1 Why stratification is mandatory

ABO is severely imbalanced: `CELLULAR_PHONE_CASE` accounts for 64,853 of 147,702
records (43.91%) and `SHOES` for 12,965 (8.78%). Imbalance is uniform across
shards (dominant-category share between 43.0% and 44.6% in all 16), so shards are
random with respect to category and stratification must be by product type.

### 5.2 Frame

The sampling frame is the 18,279 deduplicated ABO items whose `item_id` is present
in `asin2category.json` (12.55% of unique ids). Using one frame for all four
studies keeps the sample coherent across RQ1 to RQ4.

This frame is substantially better balanced than ABO overall. Its Amazon-category
distribution is Grocery and Gourmet Food 3,893; Home and Kitchen 3,576; Clothing,
Shoes and Jewelry 3,117; Tools and Home Improvement 1,868; Health and Household
1,649; Electronics 717; with a long tail. Cell Phones and Accessories accounts for
only 155 items, so ABO's dominant category is largely absent from the frame.

### 5.3 Rule

- Target n = 400 products.
- Stratify by ABO `product_type`.
- **No single `product_type` may exceed 15% of the sample (60 items).**
- Product types with fewer than 5 eligible items in the frame are excluded.
- Within stratum, sample without replacement using a seeded RNG (seed 20260829).
- Items must have a resolvable `main_image_id` and at least one `en_US`
  `bullet_point`.
- The realized stratum distribution is reported as a table in the manuscript.

**Allocation rule (added by amendment 001).** Within the cap, the target is
distributed across strata in rounds. Each round allocates the remaining budget
in proportion to each stratum's unfilled capacity, with a floor of one item per
stratum per round, then closes any stratum that has reached its cap or
exhausted its eligible items. Because 158 strata qualify and the target is 400,
this floor dominates and the resulting allocation is close to uniform rather
than proportional to stratum size. That consequence was not anticipated when
v1.0 was written and is recorded here rather than corrected, for the reasons
given in amendment 001.

### 5.4 Justification of n = 400

Paired t-test, alpha 0.05 two-sided, Bonferroni-corrected across three pairwise
condition contrasts (alpha 0.0167): power at n = 400 is 0.944 for d = 0.20 and
0.724 for d = 0.15. Prior effects in this line for grounding versus prompting ran
d = 1.14 to 2.03. The structured-versus-flat contrast is expected to be smaller,
and n = 400 retains high power well below any plausible attenuation. Three
conditions and three models gives 3,600 generations.

## 6. Ontology

### 6.1 Scope

The ontology covers products, their attributes, their media, and their offer
context, sufficient to answer the competency questions in 6.2 and no more. Classes
and properties are reused from schema.org and GoodRelations wherever an adequate
term exists. New terms are introduced only where reuse fails, and each new term is
justified in the manuscript by naming the term that was considered and why it was
inadequate.

### 6.2 Competency questions

Twenty competency questions are authored before construction and are answered by
SPARQL queries over the populated graph. Each is recorded with its query and its
result count. Questions that the ontology cannot answer are reported, not removed.
Draft themes: attribute retrieval by product; attribute recovery by inference;
category hierarchy traversal; material and colour normalisation; cross-schema
identity; media association; provenance of every asserted attribute.

### 6.3 Evaluation

- Consistency: HermiT via owlready2 (verified working, Java 21.0.11).
- Pitfalls: OOPS! REST API (verified reachable).
- Structural metrics: class and property counts, depth, reuse ratio.
- Competency-question coverage: proportion answerable, with counts.

### 6.4 Declared limitation

The ontology is authored by the research team without an external domain-expert
panel. This is stated in the limitations section, not omitted. Reuse of
established vocabularies and automated pitfall scanning partially compensate and
are described as partial compensation, not as a substitute.

## 7. Experimental conditions (RQ1, RQ3)

Four conditions, applied to the same 400 products, with the two models that
could be run (amendment 007).

- **C1 Prompt-only.** Image plus a scaffolded prompt. No product metadata.
- **C2 Flat grounding.** Image plus the raw ABO metadata record serialised as
  flat key-value text.
- **C3 Ontology-normalised grounding.** Image plus attributes retrieved from the
  populated graph, **flattened into the same key-value form as C2**, including
  attributes derived by reasoning that are absent from the raw record. C3
  differs from C2 in the provenance and cleanliness of values, not their form
  (amendment 009).
- **C4 Graph grounding** (added by amendment 010). Image plus the same graph
  content serialised as JSON-LD: typed relations, nested concept objects, the
  SKOS category hierarchy, and provenance on reasoning-derived attributes. C4
  differs from C3 in form alone.

The contrasts these support: C2 against C1 isolates grounding, C3 against C2
isolates normalisation, and C4 against C3 isolates form.

**Length control.** C2, C3 and C4 carry different token budgets by
construction, C4 substantially so because JSON-LD is verbose.
Output length is controlled by identical `max_new_tokens` and by reporting all
primary metrics both raw and normalised by output length. A contrast that
survives only unnormalised is reported as such.

**Models.** Three small vision-language models spanning roughly 0.5B to 4B
parameters were selected. **Phi-3.5-Vision could not be run and is excluded by
amendment 007.** Results are reported for SmolVLM-500M-Instruct and
Qwen2-VL-2B-Instruct, a fourfold parameter range. Exact checkpoints and
revision hashes are pinned in `environment.lock` and reported. Each model is
smoke-tested before the main run, since the environment carries `transformers`
5.15.1, a major version above the prior study.

**Decoding.** Greedy, temperature 0, fixed seed. Deterministic decoding removes
sampling variance as a confound. One generation per product per condition
per model.

## 8. Metrics

- **Attribute coverage.** Proportion of ground-truth product attributes from the
  deduplicated ABO record that appear in the generated text.
- **Metadata-unsupported mention rate** (renamed by amendment 005; was
  "unsupported-claim rate"). Proportion of lexicon values mentioned in the text
  that the metadata record does not support. **This is not a hallucination
  rate.** The models see the product image and may correctly describe
  attributes the record omits. Reported as a measure of metadata fidelity only.
- **Contradiction rate** (added by amendment 005). Proportion of mentions,
  counted ONLY over attribute types the record declares, that disagree with the
  declared value. Where the record declares no colour, a colour mention counts
  neither for nor against. This is the closest this design reaches to
  hallucination without human judgment, and it is the metric H2 is tested on.

  **Denominator.** The rate is undefined for a generation that mentions none of
  the product's declared attributes, and such generations are excluded from the
  contrast pairwise. On the SmolVLM C2-vs-C1 contrast this leaves 194 of 400
  pairs. This is the metric's domain, not missing data, and the n for every
  contradiction contrast is reported alongside the coverage n so the difference
  is visible.
- **Task compliance.** Binary, whether the output is a product description rather
  than a refusal, a repetition, or an empty string.
- **Output length.** Tokens, for the length-control analysis.
- **Inference-recovered attribute usage (RQ3).** Count and rate of attributes
  present only via reasoning that appear in C3 output. Computed over the 15-product
  recovery subgroup and reported descriptively (amendment 003).
  Note the distinction, which the manuscript must preserve: 33 products carry an
  English fabric type and all 33 gain a fabric-derived material link, but only 15
  lacked an asserted material. **15 is the recovery figure. 33 is not.**
- **Entity resolution (RQ2).** Precision, recall, F1 on WDC gold splits, reported
  separately for seen and unseen splits.

**Metric robustness.** The prior study drew reviewer criticism for lexical
matching against a small lexicon. Every coverage and factuality metric is computed
under at least two matching strategies (exact lexical, and normalised or
embedding-based), and results are reported under both. A conclusion that holds
under only one strategy is reported as unstable.

## 9. Statistical analysis plan

- Primary contrasts are paired at the product level: C3 versus C2, C3 versus C1,
  C2 versus C1, computed within each model.
- Paired t-test where the paired-difference distribution is acceptably normal by
  Shapiro-Wilk; Wilcoxon signed-rank otherwise. The decision rule is applied per
  contrast and the choice is reported.
- Effect size: Cohen's d for paired data, with 95% bootstrap confidence intervals
  (10,000 resamples, seed 20260829).
- Multiplicity: Bonferroni across the three pairwise contrasts within each model
  family. Cross-model comparisons are descriptive only.
- Per-group results are reported alongside pooled results so that any
  category-driven effect is visible. The reporting group is the **Amazon
  Reviews 2023 category** carried by every sampled product through the frame
  definition in section 5.2, NOT the ABO `product_type` sampling stratum
  (amendment 002). Groups with fewer than 10 sampled products, and the map's
  `Unknown` label, are pooled into an `other` group which is reported with its
  size and excluded from per-group estimates. On the drawn sample this gives 8
  reporting groups covering 356 of 400 products (89%).
- Sampling stratum and reporting group are deliberately different levels. The
  sample is stratified finely to maximise category diversity; it is reported
  coarsely because 151 strata averaging 2.6 products cannot support per-stratum
  estimates.
- No optional stopping. The full 400-product run completes before any inferential
  test is computed.

## 10. Personalization study (RQ4), scope and limits

Verified feasibility: within a truncated 4,000,000-line scan of each of five
review categories, users with five or more reviews on frame items numbered 1,263
(Grocery and Gourmet Food), 177 (Health and Household), 109 (Home and Kitchen),
109 (Tools and Home Improvement) and 27 (Clothing, Shoes and Jewelry), totalling
1,685. All scans were truncated, so these are lower bounds.

**Design changed by amendment 004 (31 August 2026).** The user-profile design
described below was dropped before any generation run. RQ4 is now an
**item-level attribute-salience** analysis: for each sampled product carrying
reviews, the attributes buyers actually mention in review text are extracted,
and the analysis asks whether knowledge-graph-grounded output (C3) surfaces
those attributes at a higher rate than C1 or C2. This needs reviews per
product, not per user, and 306 of 400 products qualify.

**Review coverage is a floor, not a measurement.** 2,347 reviews were attached
to 306 of 400 products (76.5%) under a scan capped at 6,000,000 lines per
category file. 17 of 21 category files hit that cap. Home and Kitchen shows
46.9% product coverage, which reflects the cap rather than an absence of
reviews. The manuscript reports the cap, the per-category truncation flags, and
the figure as a lower bound.

The three constraints below are stated in the manuscript, not discovered by
reviewers. The first two are superseded by amendment 004; the third applies
with full force to the item-level design as well:

1. **Category concentration.** 75% of usable users come from Grocery, where mean
   review length is 145 characters. Results are reported per category and no
   pooled claim is made across categories.
2. **Non-random truncation.** Counts derive from a fixed prefix of each file, not
   a random sample. The production run either scans files fully or samples at
   random offsets, and which was done is reported.
3. **Construct validity.** Reviews are written after purchase. Attributes a
   reviewer mentions are not necessarily attributes a prospective buyer wanted
   surfaced. This is an offline proxy for adaptation relevance and is labelled as
   such in the abstract, not only in the limitations.

RQ4 is a secondary contribution. If it fails, the paper stands on RQ1 to RQ3.

## 11. What this study does not claim

Recorded in advance so that framing cannot drift:

- No augmented or virtual reality system is built, deployed, or evaluated. Direct
  selling and AR-assisted demonstration are application framing only.
- No human raters, no user study, no primary data collection, no ethics approval
  required or obtained.
- No claim about live commercial deployment, conversion, or sales outcomes.
- No claim of generalisation beyond the ABO product domain and the WDC benchmark
  categories.
- No claim about GS1 vocabulary alignment.

## 12. Relationship to prior work by the same authors

This study is distinct from the authors' prior work on metadata grounding versus
prompt engineering in compute-constrained vision-language models. That study asked
whether grounding helps. This one asks whether the representational structure of
the grounding matters, and adds an ontology, a populated knowledge graph, and a
cross-schema interoperability evaluation that the prior study did not contain.
The prior study is cited explicitly, its findings are stated as the premise for
RQ1, and the sample here is drawn under a different frame and a different
stratification rule so that no product sample is shared. This paragraph, or its
equivalent, appears in the manuscript.

## 13. Reproducibility and artifacts

Deposited with a DOI (Zenodo) at submission:

- The OWL ontology file and its documentation
- All 20 competency questions with their SPARQL queries and result counts
- The populated knowledge graph serialisation
- `linked_asins.json` and the realised 400-product sample with its seed
- All raw generations, all scored outputs
- Every analysis script, including the four availability probes
- `environment.lock` pinning package and model checkpoint versions
- This protocol, unmodified, plus its amendment log
- A `results_manifest.json` emitted by script, containing every number cited in
  the manuscript

**No number appears in the manuscript that is not present in
`results_manifest.json`.** No citation enters the bibliography without a
resolvable DOI verified at the time of writing.

## 13a. Preregistered subset analysis (amendment 005)

H1 and H2 are tested over the full sample AND over the subset of products where
the knowledge graph supplies something the flat record cannot. Both are
reported; neither is presented alone.

Measured before any valid C3 generation existed, over 400 products:

| graph contribution | products |
|---|---|
| normalised colour differing from the raw string | 56 |
| material recovered from fabric type | 15 |
| **union (the subset)** | **62 (15.5%)** |

The union is 62, not 71: nine products have both a translated colour and a
recovered material, so the two groups overlap. The figure is computed from the
graph by `build_12_analyse.py`, not summed by hand.

Parent category is available for 379 products but adds one short phrase to an
otherwise identical line, and is not counted as a substantive contribution.

Rationale. On roughly 82% of products C2 and C3 differ only in labelling, so
those products contribute a near-null comparison by construction. A null over
the full sample would therefore be uninformative on its own. The subset is
where the hypotheses can actually be tested, and it is fixed here, in advance,
so it cannot be selected after seeing results.

Power on the subset: at n = 62, paired, 80% power corresponds to d = 0.36 at
alpha 0.05 two-sided, and d = 0.42 under the Bonferroni correction over three
contrasts. The full sample at n = 400 reaches d = 0.16 under the same
correction. The subset is therefore the meaningful test but much the less
sensitive one, and both figures are reported so the reader can see the trade.
An effect below d = 0.42 will not be detectable on the subset, and a null there
must be read as inconclusive rather than as evidence of no effect.

## 14. Amendment log

| ID | Date | Section | Change | Reason |
|----|------|---------|--------|--------|
| 001 | 2026-08-30 | 5.3 | Allocation rule stated explicitly; sample retained as drawn | v1.0 fixed the cap, minimum and seed but left the allocation rule unspecified. The implementation floors each stratum at one item per round, which with 158 qualifying strata yields near-uniform rather than proportional allocation. |
| 002 | 2026-08-30 | 9 | Per-group reporting moved from ABO `product_type` to the external Amazon Reviews category; `other` group defined | 400 products over 151 strata averages 2.6 per stratum, so per-stratum estimates are not possible. Three groupings were tested; see below. |

### Amendment 001, detail

The sample was **not** redrawn. Redrawing after seeing the realised
distribution would substitute a distribution chosen with knowledge of the data
for one produced by a preregistered rule, which is a worse failure than the
one being fixed. What the near-uniform allocation cost is per-stratum
reporting, addressed in amendment 002. What it bought is category diversity:
the largest stratum is 1.5% of the sample against a 15% cap, and
`CELLULAR_PHONE_CASE` is 0.25% against 43.91% corpus-wide.

The consequence for representativeness is stated in the manuscript: the sample
is deliberately not proportional to the frame. `GROCERY` is 2,874 of 9,345
eligible items (30.7%) but receives 6 places (1.5%). Pooled estimates are
therefore estimates over a diversity-weighted sample, not over the ABO
population, and no population-level claim is made.

### Amendment 002, detail

Three groupings were tested against criteria fixed before each run: at least 5
groups of at least 10 products, covering at least 60% of the sample. The
thresholds were never changed.

1. **ABO node path, first segment.** Returned VIABLE (12 groups, 278 products,
   69.5%), but the check was defective: `Products` (47), `Departments` (28),
   `カテゴリー別` (16) and `Categories` (5) are container segments, not
   categories. 4 of the 12 groups were meaningless. The pass was rejected.
2. **ABO node path, container segments skipped, non-Latin trees excluded.**
   Groups became meaningful but coverage fell to 58%, below the unchanged 60%
   threshold. NOT VIABLE. Two further artifacts appeared: `Women` (22) and
   `Men` (5) are apparel department segments, and 52 products were
   unassignable (41 with no `node`, 11 never leaving a container). The ABO node
   tree was abandoned as a grouping basis.
3. **Amazon Reviews 2023 category.** 21 categories, 0 products missing a
   category, 9 groups of at least 10 covering 368 products (92%). After pooling
   the map's `Unknown` label into `other`, 8 groups covering 356 (89%).
   VIABLE, and adopted.

**Why selecting among groupings here cannot bias the results.** At the time of
this amendment no generation had been run and no metric computed. There was no
outcome for the choice to be steered toward. Had any result existed, the
correct action would have been to drop per-group reporting rather than search
for a grouping. The stopping rule was written into the check before it ran: had
pass 3 failed, section 9 would have dropped the per-group promise instead of a
fourth attempt.

| 003 | 2026-08-30 | 2, 8, 9 | H4 redesignated exploratory; reported descriptively with no inferential test | Recovery population is 15 of 400 (3.75%), measured after population and before any generation run. Underpowered for any effect below d = 0.78. |
| — | 2026-08-30 | (correction, not a protocol change) | `coverage` block of `population_report.json` superseded by `coverage_audit.json` | Counters divided occurrence counts by product count and labelled the result a rate. Normalised colour was reported as 0.9025 where product-level coverage is 0.2275 (91 of 400). |

### Amendment 003, detail

Measured from the populated graph, independently confirmed by CQ8 returning
exactly 15 rows:

| quantity | value |
|---|---|
| products with an English fabric type | 33 |
| of those, already asserting a material | 18 |
| **recovery population (H4)** | **15** (3.75% of the sample) |
| fabric-derived material links, all products | 33 |

Power at n = 15, paired, alpha 0.05, two-sided: smallest detectable effect at
80% power is d = 0.78; power is 0.19 at d = 0.30 and 0.44 at d = 0.50.

The cause is in the source data, not the design. `fabric_type` has 8.5% fill in
the drawn sample, and most products that carry one also assert a material
directly, leaving little for the entailment to recover. The predicted risk was
recorded in v1.1 before population, and the threshold for acting on it was set
in advance at 30.

The alternative would have been to enlarge the sample until the subgroup
reached 30. That was rejected: it would mean choosing a sample size to make one
underpowered subgroup testable, after seeing that subgroup's size, which is
sample-size hacking regardless of intent. H1 to H3 are unaffected and retain
n = 400.

### Data correction, detail

`coverage_audit.json` recomputes coverage from the graph as the number of
distinct products carrying at least one value. It supersedes the `coverage`
block of `population_report.json` for every figure cited in the manuscript.
Both files are deposited; the superseded one is not deleted.

Corrected product-level coverage on the drawn sample: colour surface string
44.75%, colour normalised 22.75%, material surface 28.75%, material normalised
32.5%, fabric type 8.25%, each dimension and weight 75.75%, keywords 89.75%,
discarded listings 2.25% (9 products).

Consequence for competency questions: CQ5 and CQ6 are answerable only for the
22.75% of products carrying a normalised colour. This is a property of ABO,
which supplies `standardized_values` on a minority of colour entries, and is
reported as a coverage limit rather than an ontology defect.

| 004 | 2026-08-31 | 10 | RQ4 user-profile design dropped; replaced by item-level attribute salience | Only 20 users reviewed 3 or more sampled products, against a threshold of 30 required for a leave-one-out profile. Measured before any generation run. |

### Amendment 004, detail

Measured from the review harvest, 2,347 reviews across 2,213 distinct users:

| distinct sampled products reviewed | users |
|---|---|
| 1 | 2,118 |
| 2 | 75 |
| 3 | 10 |
| 4 | 4 |
| 5 | 6 |

Users with 3 or more products: **20**, against a threshold of 30 fixed before
the check ran. A leave-one-out design needs 3 products so that at least 2
reviews remain in the profile.

The failure is user count, not text volume. Median profile depth after
worst-case holdout was 752 characters, well past the 200-character criterion.
There are simply too few users who reviewed several of the 400 sampled
products, which follows from drawing 400 items from a 9,345-item frame.

**A defective check is recorded here, as with amendment 002.** `build_07`
applied a threshold of 30 users with 2 or more products and returned 98, so
RQ4 passed by the letter. That threshold counted the wrong quantity: 2 products
leaves a ONE-review profile after holdout. The corrected check measured users
with 3 or more products and profile character depth. Two reported figures
differ for the same reason: 98 counts users with 2+ reviews, 95 counts users
with 2+ distinct products.

**Item-level design adopted.** For each product with reviews, attribute values
asserted in the graph are matched against review text to identify which
attributes buyers mention. The analysis asks whether C3 surfaces those
attributes at a higher rate than C1 or C2. RQ4 remains exploratory and remains
an offline proxy. The post-purchase validity limitation in section 10 is
unchanged and applies with equal force: what a reviewer mentions after buying
is not necessarily what a prospective buyer wanted surfaced beforehand.

| 010 | 2026-09-01 | 7 | Fourth condition C4 added: the graph serialised as a graph in JSON-LD | Amendment 009 established that C2 and C3 are both flat serialisations, so structure was never tested. C4 supplies the missing manipulation. |
| 009 | 2026-09-01 | 1, 2, 7, title | Claim narrowed: the study tests ontology-derived NORMALISATION within a flat serialisation, not structured versus flat grounding | Both grounded conditions serialise to flat key-value text. The graph's structure is flattened in prompt construction, so the independent variable is value normalisation plus a category label, not structure. |
| 008 | 2026-09-01 | 2, 8 | H4 reported as untestable by this design, not as a null or a positive result | C2 carries the raw fabric-type string, which is usually the same word as the recovered material, so the C2/C3 contrast cannot separate reasoning from repetition. |
| 007 | 2026-09-01 | 7 | Phi-3.5-Vision excluded; results reported for two models | Its distributed implementation exposes no `generate` method under transformers 5.15.1. A software incompatibility, not a result. |
| 006 | 2026-08-31 | 1, 2, 3.3, 8 | RQ2 and H3 withdrawn; WDC Products no longer used; CQ15 reported unmet | The ontology-mediated mechanism (normalisation plus typed attribute comparison) has no purchase on the WDC benchmark. Measured before any RQ2 experiment was built. |
| 005a | 2026-08-31 | 13a | Subset size corrected from ~71 to 62; contradiction-rate denominator documented | The two contributing groups overlap on nine products, so the union is 62, not the sum. The contradiction rate is undefined where no declared attribute is mentioned, so its contrasts rest on fewer pairs than coverage. |
| 005 | 2026-08-31 | 7, 8, 13a | C3 prompt defect corrected and 328 generations discarded; unsupported-claim metric renamed and a contradiction rate added; subset analysis preregistered | C3 omitted attributes C2 supplied, confounding H1 and H2. The original metric was misnamed given that models see the image. The graph contributes on only ~18% of products. |

### Amendment 005, detail

**C3 prompt defect.** The C3 builder in `build_10_generate.py` emitted Name,
Brand, Product type, normalised colour, normalised material and dimensions and
nothing else. Measured against C2 across 400 products it dropped style (119),
colour (88: 179 products had one, 91 gained a normalised concept), shape (38),
fabric (33), finish (13) and pattern (8). C3 prompts therefore carried FEWER
facts than C2 on much of the sample.

This confounded H1 and H2: a lower C3 score could not be distinguished from
"C3 was given less information". The flawed run bears that out. On 328
products, C3 scored coverage 0.343 against C2's 0.375 and contradiction rate
0.315 against 0.290 — worse on both, in the direction the missing attributes
predict.

Correction in `build_10b_generate.py`: C3 is now a factual superset of C2.
Colour falls back to the raw string where no normalised concept exists;
material likewise; style, pattern, shape and finish are emitted from the
graph's attribute assertions. A preflight check compares the two prompts
value-by-value for every product and REFUSES TO RUN if C3 omits any value C2
supplies. Label-only differences (C2 "Length", C3 "Depth" via the schema.org
mapping) are ignored.

**Discarded data.** All 328 C3 generations produced before this correction are
excluded and regenerated. C1 and C2 generations are unaffected: 800 rows are
retained. The discarded rows remain in the deposited JSONL, tagged
`prompt_build: build_10`, and the analysis excludes them by that tag. They are
not deleted from the record.

**Metric rename.** The original "unsupported-claim rate" returned 0.60-0.70
across all conditions. It counted any mention not backed by the metadata
record, but the models see the image, so a correct observation the record omits
was scored as unsupported. Renamed metadata-unsupported mention rate, and a
contradiction rate added over declared attribute types only. On the same data
the two diverge as expected: C1 0.696 vs 0.406, C2 0.597 vs 0.290. Roughly half
the original figure was image-visible detail, not error.

**A related correction.** `build_11_score.py` reported 42 products with a
reasoning-recovered attribute by counting any normalised material whose label
differed from the asserted string, so "100% Cotton" normalising to "cotton"
scored as recovered. The H4 population is 15, as `build_11b_score.py` now
reports. RQ3 is computed on those 15.

### Amendment 010, detail

Amendment 009 recorded that the study as run varied ontology-derived value
normalisation within a flat serialisation, and did not test structure. This
amendment adds the condition that does.

**C4, graph grounding.** The product is presented as a JSON-LD node: typed
relations rather than key-value lines, nested concept objects for normalised
colour and material, the SKOS `broader` hierarchy for product type, and
`derivationMethod` and `sourceField` on reasoning-derived attributes. What C3
flattens, C4 preserves.

**Why JSON-LD and not Turtle.** Turtle is the more obvious graph serialisation
but confounds structure with syntax familiarity: a small model performing worse
on Turtle might be reacting to unfamiliar notation rather than to structure.
JSON-LD is a W3C graph serialisation carrying the same information in a syntax
these models have seen extensively. The manipulation is therefore structure,
not notation. This choice is stated in the manuscript so a reader can disagree
with it.

**Preflight.** C4 is held to the same requirement as C3: it must carry every
value C2 supplies. The check parses the JSON-LD body and walks it rather than
scraping it, after a regex version was found to miss every array element but
the last, which would have let a C4 prompt silently drop bullet points.

**Scope of the added contrast.** C4 against C3 isolates form, since both carry
ontology-normalised values and differ only in serialisation. C4 against C2
combines normalisation and form. Both are reported.

**Cost.** 800 generations: 400 products, two models. Scoring, statistics and
the subset analysis are unchanged.

**What this does not resolve.** The models remain two, both below 3B. Metrics
remain automatic. A null on C4 would mean graph-shaped input does not change
these metrics for these models on this task, not that structure is irrelevant
in general.

### Amendment 009, detail

**The defect.** RQ1 and H1 were framed as testing whether the *structure* of
grounding matters. Inspection of the prompts shows the design does not test
that. Condition C3 serialises the graph into flat key-value lines:

    Name: ...
    Brand: ...
    Product type: OUTDOOR_LIVING (category: Conversation Sets)
    Colour (normalised): black
    Material: cotton (derived from fabric type)

Typed relations, the class hierarchy, and the provenance graph are flattened
away in serialisation. What reaches the model is C2 with normalised values, one
parenthetical category label, and derivation markers. Median prompt lengths are
779 and 811 characters, a 4% difference.

The independent variable is therefore **ontology-derived value normalisation
within a flat serialisation**, not structure.

**Cause.** Amendment 005 required C3 to be a factual superset of C2 so that H1
and H2 could not be confounded by C3 carrying less information. That fix was
correct and necessary. It also forced C3 into C2's shape, and the collapse of
the independent variable was not noticed at the time.

**What the results support.** Normalising attribute values, adding a parent
category, and marking derivations changes nothing measurable in generated text,
with effects between -0.067 and 0.077 and intervals excluding d = 0.17,
replicated across two model sizes. This is a real and reportable finding.

**What they do not support.** Any claim about ontological structure, typed
relations, or graph topology affecting generation. The design never presented
the graph as a graph.

**Decision.** The claim is narrowed throughout: title, abstract, research
questions, and discussion. The paper states explicitly that both grounded
conditions were flat serialisations and that presenting the graph as a graph is
untested.

**What a clean test needs.** A fourth condition serialising the graph as a
graph, for instance Turtle triples or nested JSON, contrasted against the flat
conditions. That is 800 additional generations over 400 products and two
models, with scoring and analysis unchanged. It is recorded as the primary
future work and is not attempted here.

### Amendment 008, detail

H4 asked whether attributes recovered by subproperty entailment appear in
generated text. The measured figures over the 15-product recovery population,
strict matching, as a proportion of the 24 recovered attributes available:

| model | C1 prompt only | C2 flat | C3 graph |
|---|---|---|---|
| SmolVLM-500M | 0.000 | 0.417 | 0.417 |
| Qwen2-VL-2B | 0.083 | 0.792 | 0.958 |

The base rates confirm these materials are essentially never produced from the
image alone, so usage in C2 and C3 comes from the prompt.

**The contrast is confounded and cannot test H4.** C2 emits a `Fabric:` line
carrying the raw fabric-type string. Recovery is the entailment from fabric
type to material, so the recovered material is usually the same word as the
fabric type. Both prompts therefore contain that word; C3 labels it `Material:`
and marks it as derived, C2 labels it `Fabric:`.

What the C2-to-C3 difference measures is whether relabelling a fabric type as a
derived material changes how often a model repeats it. It does not measure
whether reasoning supplied a fact the model would otherwise lack.

Qwen's rise from 0.792 to 0.958 must therefore NOT be reported as evidence that
reasoning-recovered attributes are used. SmolVLM shows no change at all.

**Cause.** This follows from amendment 005, which required C3 to be a factual
superset of C2 so that H1 and H2 could not be confounded by C3 carrying less.
Satisfying that requirement means C2 retains its fabric-type line. Testing H4
cleanly would require a fourth condition in which fabric type is withheld from
the flat prompt, which the design does not include.

**Decision.** H4 is reported as untestable by this design. The figures above
appear in the results with the confound stated. No claim is made in either
direction. This supersedes the exploratory designation in amendment 003, which
assumed the contrast was merely underpowered rather than confounded.

A clean test needs a condition in which the recovered attribute appears in no
other form in the prompt. That is noted as future work.

### Amendment 007, detail

Phi-3.5-Vision-Instruct was to be the third and largest model. It could not be
executed. Three obstacles were addressed in sequence and the fourth was fatal:

1. The model requested Flash Attention 2, which it does not support. Resolved
   by setting `_attn_implementation` on the config before construction, since
   passing the argument to `from_pretrained` was insufficient.
2. Loading succeeded only through `AutoModelForCausalLM`, not the
   image-text-to-text classes that worked for the other two models.
3. The processor required a literal `<|image_1|>` tag rather than the chat
   template's image placeholder, failing with "0 image tags and 1 images".
   Resolved by inserting the tag when the templated text carries no image
   reference.
4. **`Phi3VForCausalLM` does not inherit from `GenerationMixin` and therefore
   has no `generate` method.** transformers emitted this warning twice during
   loading. The change originates in transformers 4.50; the model's remote code
   predates it and was not updated.

Two options were rejected.

Pinning an older transformers version would have changed the execution
environment for SmolVLM and Qwen, whose 2,400 generations were already
complete, and would have required rerunning them for comparability.

Attaching `GenerationMixin` to the class at runtime would route generation
through an inheritance path the model was never tested under, on the one model
whose output could not then be checked against a working reference. A quietly
malfunctioning third model is worse for the paper than a documented exclusion.

**Consequence.** The study reports two models spanning 0.5B to 2B parameters, a
fourfold range, with 2,400 generations across three conditions and 400 paired
products. The parameter range narrows and the claim "across model scale" rests
on two points rather than three. This is stated in the limitations.

The failure is itself relevant to the paper's framing. A model marketed for
compute-constrained deployment was unusable on current tooling for reasons
unrelated to compute.

### Amendment 006, detail

RQ2 claimed that ontology-mediated entity resolution would beat string and
embedding baselines on WDC Products. The mechanism was normalisation through
the SKOS colour and material concepts, plus typed attribute comparison of brand
against brand. Feasibility criteria were fixed in advance: at least 30% of gold
pairs carrying a brand on both sides, and at least 20% of offers containing a
term from our normalised vocabulary.

Measured per dataset:

| dataset | n | brand both sides | vocabulary reach |
|---|---|---|---|
| WDC Products 2022, pairwise sample | 50 | 16% | 54% |
| WDC 2020, shoes | 25 | 8% | 68% |
| WDC 2020, computers | 25 | 52% | 20.0% |

No dataset passes both criteria with any margin. Computers passes brand at 52%
but reaches the vocabulary threshold exactly, on 5 offers of 25, and those five
matches are generic colour and material words (metal, silver, white, purple,
black). Two servers both being black carries no identity signal.

**A defective check is recorded here, as with amendments 002 and 004.** The
feasibility script returned VIABLE twice by taking the maximum across four
separate files, so criterion 1 passed on computers and criterion 2 on shoes.
Both criteria must hold on one dataset. The verdict was wrong both times and
was overridden by inspection, not by the script.

**The mechanism also targets the wrong fields.** The WDC 2020 files carry
`brand` null on 92% of shoe pairs but populate `specTableContent` and
`keyValuePairs` on every record. WDC's structure lives in specification tables,
which the ontology was not designed to model. Redesigning around spec tables
would be a different research question, not a repair.

**Decision.** RQ2 and H3 are withdrawn. No entity-resolution experiment is
built and no null result is reported, because a null from a mechanism never
shown to be applicable would say nothing about ontology-mediated matching. WDC
Products is no longer used. CQ15 is reported as an unmet competency question
with this reason, and competency coverage stands at 19 of 20.

The paper rests on the ontology and its evaluation, the populated multimodal
knowledge graph, and the grounding experiment.

### Pending, not yet an amendment

**RESOLVED by amendment 003 on 30 August 2026.** The recovery population was
counted at 15 and H4 was redesignated exploratory before any generation run, as
this note required.

One expectation recorded here was wrong and is corrected for the record: the
fabric-type values were expected to be predominantly non-English. In the drawn
sample 33 of 34 carry an `en_US` value. The small recovery population is caused
by products asserting a material directly, not by language filtering.

**RESOLVED by amendment 006 on 31 August 2026.** RQ2 was dropped, exactly as
this note required, before any RQ2 experiment was built.

Nothing else is currently pending.
