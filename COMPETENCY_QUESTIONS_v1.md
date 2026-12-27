# Competency Questions v1.0

**Authored:** 29 August 2026, before ontology construction, per Protocol v1.0 §6.2.

A competency question is a question the ontology must be able to answer. These
were written first; the ontology is then built to answer them. Questions the
finished ontology cannot answer are reported in the manuscript as unmet, not
deleted.

Each question below names the ABO, WDC, or review fields it depends on. Every
field cited was verified present, with its fill rate, in the availability probes
of 29 August 2026.

---

## A. Attribute retrieval

**CQ1.** What attributes are asserted for a given product?
*Depends on:* `brand`, `color`, `material`, `style`, `item_weight`,
`item_dimensions`, `fabric_type`, `pattern`, `item_shape`, `finish_type`.
*Answer type:* set of attribute-value pairs.

**CQ2.** What is the brand of a given product, and which other products in the
graph share that brand?
*Depends on:* `brand` (99.96% fill).
*Answer type:* one brand, set of products.

**CQ3.** Which products belong to a given product type?
*Depends on:* `product_type` (100% fill, 576 distinct values).
*Answer type:* set of products with count.

**CQ4.** Given a product type, what is its parent category and what are its
sibling types?
*Depends on:* `product_type`, `node` (95.29% fill).
*Answer type:* one parent, set of siblings. Tests whether the category hierarchy
is navigable rather than a flat string set.

**CQ18.** Which products have physical dimensions, and in what units are they
expressed?
*Depends on:* `item_dimensions` (29.34%), `item_weight` (71.90%).
*Answer type:* set of products with typed quantity and unit.

## B. Normalisation

**CQ5.** Which products have a colour whose normalised value is a given colour?
*Depends on:* `color`, which carries both `value` and `standardized_values`.
*Answer type:* set of products.

**CQ6.** Which distinct surface colour strings map to the same normalised colour?
*Depends on:* `color.value` versus `color.standardized_values`.
*Answer type:* normalised colour to set of surface strings. This is the question
that demonstrates whether normalisation is doing real work.

**CQ7.** What material is a product made of, and which other products share it?
*Depends on:* `material` (36.28%), `fabric_type` (5.55%).
*Answer type:* set of materials, set of products.

## C. Inference and recovery

**CQ8.** Which products lack an explicitly asserted material but have one
derivable by reasoning from product type or fabric type?
*Depends on:* `material`, `fabric_type`, `product_type`.
*Answer type:* set of products with derived material. Directly supports H4.

**CQ9.** For a given product, which attributes were asserted in the source record
and which were derived by reasoning?
*Answer type:* two disjoint sets. Supports H4 and the RQ3 metric.

**CQ10.** What is the provenance of each asserted attribute, meaning its source
dataset and source field?
*Answer type:* attribute to source dataset and field. Required so that the
unsupported-claim metric can distinguish an unsupported generation from an
attribute the graph legitimately inferred.

**CQ20.** Which product types have fewer than five eligible items in the sampling
frame?
*Depends on:* frame membership and eligibility criteria.
*Answer type:* set of product types. Drives the stratum-exclusion rule in
Protocol §5.3, so it must be answerable by query rather than by ad hoc script.

## D. Media

**CQ11.** Which images are associated with a given product, and which is primary?
*Depends on:* `main_image_id` (99.61%), `other_image_id` (93.42%).
*Answer type:* one primary image, set of additional images.

**CQ12.** Which products have more than one associated image?
*Answer type:* set of products with image count.

## E. Cross-schema identity and interoperability

**CQ13.** Which listings correspond to the same product across different
marketplaces?
*Depends on:* `item_id`, `domain_name`, `country`, `marketplace`.
*Answer type:* set of listing groups. Grounded in the 1,932 verified duplicate
`item_id` groups.

**CQ14.** For a product with marketplace variants, which variant was retained by
the deduplication rule and which were discarded, and on what ground?
*Answer type:* one retained listing, set of discarded listings with reason.
Makes Protocol §4 auditable by query rather than by trusting a script.

**CQ15.** Which WDC Products offers are asserted to denote the same product as a
given ABO item, and what is the evidence for that assertion?
*Depends on:* WDC gold-standard match labels.
*Answer type:* set of offers with evidence. Supports RQ2.

**CQ19.** Which products of a given type carry an attribute set complete enough
for demonstration-content generation, defined as having a resolvable primary
image, a brand, at least one `en_US` bullet point, and at least one physical
attribute?
*Answer type:* set of products. Operationalises the eligibility criterion in
Protocol §5.3.

## F. Customer signal

**CQ16.** Which products in the graph have at least one customer review, and how
many reviews does each have?
*Depends on:* review `asin` joined to ABO `item_id`, verified at 12.55% join rate.
*Answer type:* set of products with review counts.

**CQ17.** For a given product type, which product attributes are most frequently
mentioned in the review text of its products?
*Depends on:* review `text`, product attributes.
*Answer type:* ranked attribute list with frequencies. Supports RQ4 and is the
only competency question whose answer depends on text mining rather than on
asserted or inferred triples. If it proves unanswerable at acceptable precision,
that is reported.

---

## Coverage reporting

At evaluation, each question is recorded as:

| Field | Meaning |
|-------|---------|
| `cq_id` | CQ1 to CQ20 |
| `sparql` | the exact query text |
| `answerable` | whether the ontology supports the query at all |
| `n_results` | result count on the populated graph |
| `notes` | any qualification |

Both the answerable proportion and the list of unmet questions go in the
manuscript.
