# Results tables

Protocol v1.9. Seed 20260829. Generated 2026-09-02T14:07:43.349977+00:00.

Analysed 3200 rows; 0 excluded as defective C3 (amendment 005).

## Full sample

| model | contrast | metric | n | mean diff | d | 95% CI | p (Bonf.) | test |
|---|---|---|---|---|---|---|---|---|
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | contradiction_rate_lenient | 329 | -0.1450 | -0.401 | [-0.51, -0.30] | 1.62e-10 | wilcoxon |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | contradiction_rate_strict | 325 | -0.1416 | -0.388 | [-0.49, -0.28] | 1.12e-09 | wilcoxon |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | coverage_lenient | 400 | 0.3988 | 1.187 | [1.10, 1.29] | 1.89e-48 | wilcoxon |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | coverage_strict | 400 | 0.3839 | 1.163 | [1.07, 1.26] | 4.20e-48 | wilcoxon |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | output_words | 400 | 7.9525 | 0.205 | [0.11, 0.31] | 1.06e-03 | wilcoxon |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | task_compliance | 400 | 0.0000 | 0.000 | [0.00, 0.00] | 1.00e+00 | none |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | contradiction_rate_lenient | 329 | -0.1301 | -0.367 | [-0.48, -0.26] | 4.76e-09 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | contradiction_rate_strict | 325 | -0.1286 | -0.362 | [-0.47, -0.26] | 9.56e-09 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | coverage_lenient | 400 | 0.3908 | 1.166 | [1.08, 1.27] | 2.92e-47 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | coverage_strict | 400 | 0.3771 | 1.133 | [1.05, 1.23] | 1.31e-46 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | output_words | 400 | 6.3300 | 0.165 | [0.07, 0.26] | 2.72e-02 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | task_compliance | 400 | -0.0025 | -0.050 | [-0.09, 0.00] | 1.00e+00 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | contradiction_rate_lenient | 395 | 0.0154 | 0.099 | [-0.00, 0.20] | 3.27e-01 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | contradiction_rate_strict | 395 | 0.0105 | 0.067 | [-0.03, 0.17] | 1.00e+00 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | coverage_lenient | 400 | -0.0081 | -0.036 | [-0.13, 0.06] | 1.00e+00 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | coverage_strict | 400 | -0.0068 | -0.030 | [-0.13, 0.07] | 1.00e+00 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | output_words | 400 | -1.6225 | -0.067 | [-0.16, 0.03] | 1.00e+00 | wilcoxon |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | task_compliance | 400 | -0.0025 | -0.050 | [-0.09, 0.00] | 1.00e+00 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | contradiction_rate_lenient | 329 | -0.1644 | -0.469 | [-0.58, -0.37] | 1.01e-13 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | contradiction_rate_strict | 324 | -0.1596 | -0.457 | [-0.56, -0.35] | 5.55e-13 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | coverage_lenient | 400 | 0.3269 | 1.062 | [0.98, 1.15] | 1.03e-45 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | coverage_strict | 400 | 0.3093 | 1.034 | [0.95, 1.12] | 7.66e-45 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | output_words | 400 | -28.1275 | -0.632 | [-0.75, -0.53] | 4.83e-26 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | task_compliance | 400 | -0.0050 | -0.071 | [-0.11, 0.00] | 9.44e-01 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | contradiction_rate_lenient | 394 | -0.0197 | -0.095 | [-0.19, 0.00] | 6.25e-01 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | contradiction_rate_strict | 393 | -0.0246 | -0.119 | [-0.22, -0.02] | 1.48e-01 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | coverage_lenient | 400 | -0.0719 | -0.295 | [-0.39, -0.20] | 1.59e-07 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | coverage_strict | 400 | -0.0746 | -0.310 | [-0.40, -0.22] | 3.31e-08 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | output_words | 400 | -36.0800 | -0.967 | [-1.09, -0.85] | 1.54e-45 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | task_compliance | 400 | -0.0050 | -0.071 | [-0.11, 0.00] | 9.44e-01 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | contradiction_rate_lenient | 394 | -0.0352 | -0.169 | [-0.27, -0.07] | 6.18e-03 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | contradiction_rate_strict | 393 | -0.0339 | -0.173 | [-0.27, -0.08] | 3.91e-03 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | coverage_lenient | 400 | -0.0638 | -0.253 | [-0.35, -0.16] | 3.91e-06 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | coverage_strict | 400 | -0.0678 | -0.272 | [-0.37, -0.18] | 7.68e-07 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | output_words | 400 | -34.4575 | -0.960 | [-1.09, -0.84] | 8.50e-46 | wilcoxon |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | task_compliance | 400 | -0.0025 | -0.050 | [-0.09, 0.00] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | contradiction_rate_lenient | 200 | -0.1139 | -0.296 | [-0.43, -0.16] | 4.80e-04 | wilcoxon |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | contradiction_rate_strict | 194 | -0.1302 | -0.329 | [-0.47, -0.20] | 1.49e-04 | wilcoxon |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | coverage_lenient | 400 | 0.2852 | 0.897 | [0.79, 1.02] | 1.07e-40 | wilcoxon |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | coverage_strict | 400 | 0.2757 | 0.885 | [0.78, 1.00] | 1.60e-40 | wilcoxon |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | output_words | 400 | 42.9400 | 0.749 | [0.63, 0.88] | 6.79e-41 | wilcoxon |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | task_compliance | 400 | 0.2400 | 0.429 | [0.33, 0.53] | 1.80e-14 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | contradiction_rate_lenient | 201 | -0.1025 | -0.294 | [-0.43, -0.16] | 3.46e-04 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | contradiction_rate_strict | 195 | -0.1154 | -0.320 | [-0.45, -0.19] | 2.18e-04 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | coverage_lenient | 400 | 0.2803 | 0.837 | [0.72, 0.95] | 6.41e-38 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | coverage_strict | 400 | 0.2707 | 0.837 | [0.72, 0.96] | 1.83e-38 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | output_words | 400 | 43.4550 | 0.763 | [0.65, 0.89] | 1.54e-42 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | task_compliance | 400 | 0.2575 | 0.469 | [0.37, 0.57] | 1.18e-16 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | contradiction_rate_lenient | 319 | 0.0119 | 0.057 | [-0.05, 0.17] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | contradiction_rate_strict | 318 | 0.0124 | 0.057 | [-0.05, 0.17] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | coverage_lenient | 400 | -0.0049 | -0.021 | [-0.12, 0.08] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | coverage_strict | 400 | -0.0049 | -0.021 | [-0.12, 0.08] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | output_words | 400 | 0.5150 | 0.013 | [-0.09, 0.11] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | task_compliance | 400 | 0.0175 | 0.077 | [-0.02, 0.17] | 7.60e-01 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | contradiction_rate_lenient | 194 | -0.1303 | -0.337 | [-0.48, -0.20] | 5.92e-05 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | contradiction_rate_strict | 187 | -0.1505 | -0.385 | [-0.52, -0.25] | 7.50e-06 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | coverage_lenient | 400 | 0.1542 | 0.525 | [0.41, 0.65] | 1.71e-22 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | coverage_strict | 400 | 0.1458 | 0.514 | [0.40, 0.64] | 1.18e-22 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | output_words | 400 | 39.1525 | 0.596 | [0.51, 0.69] | 1.39e-30 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | task_compliance | 400 | 0.2500 | 0.512 | [0.42, 0.60] | 4.16e-19 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | contradiction_rate_lenient | 265 | -0.0013 | -0.004 | [-0.13, 0.11] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | contradiction_rate_strict | 263 | -0.0027 | -0.008 | [-0.13, 0.11] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | coverage_lenient | 400 | -0.1310 | -0.419 | [-0.52, -0.32] | 2.92e-15 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | coverage_strict | 400 | -0.1299 | -0.422 | [-0.53, -0.32] | 1.97e-15 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | output_words | 400 | -3.7875 | -0.051 | [-0.15, 0.05] | 8.68e-02 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | task_compliance | 400 | 0.0100 | 0.028 | [-0.07, 0.13] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | contradiction_rate_lenient | 263 | -0.0127 | -0.043 | [-0.17, 0.08] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | contradiction_rate_strict | 261 | -0.0144 | -0.046 | [-0.17, 0.07] | 1.00e+00 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | coverage_lenient | 400 | -0.1260 | -0.387 | [-0.50, -0.29] | 1.67e-14 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | coverage_strict | 400 | -0.1249 | -0.391 | [-0.50, -0.29] | 7.10e-15 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | output_words | 400 | -4.3025 | -0.059 | [-0.16, 0.04] | 8.69e-02 | wilcoxon |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | task_compliance | 400 | -0.0075 | -0.023 | [-0.12, 0.08] | 1.00e+00 | wilcoxon |

## Preregistered subset (n = 62)

| model | contrast | metric | n | mean diff | d | 95% CI | p (Bonf.) |
|---|---|---|---|---|---|---|---|
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | contradiction_rate_lenient | 60 | -0.2939 | -0.785 | [-1.08, -0.54] | 5.78e-07 |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | contradiction_rate_strict | 60 | -0.3036 | -0.819 | [-1.13, -0.56] | 2.07e-07 |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | coverage_lenient | 62 | 0.5876 | 2.430 | [2.00, 3.10] | 1.09e-26 |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | coverage_strict | 62 | 0.5882 | 2.466 | [2.00, 3.22] | 9.63e-11 |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | output_words | 62 | 5.3065 | 0.147 | [-0.10, 0.41] | 1.00e+00 |
| qwen2vl-2b | C2_flat_vs_C1_prompt_only | task_compliance | 62 | 0.0000 | 0.000 | [0.00, 0.00] | 1.00e+00 |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | contradiction_rate_lenient | 60 | -0.2582 | -0.659 | [-0.97, -0.41] | 2.21e-05 |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | contradiction_rate_strict | 60 | -0.2701 | -0.697 | [-0.99, -0.44] | 7.50e-06 |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | coverage_lenient | 62 | 0.5892 | 2.516 | [2.06, 3.24] | 6.54e-11 |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | coverage_strict | 62 | 0.5880 | 2.527 | [2.08, 3.24] | 1.39e-27 |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | output_words | 62 | 7.9355 | 0.216 | [-0.03, 0.50] | 5.61e-01 |
| qwen2vl-2b | C3_kg_grounded_vs_C1_prompt_only | task_compliance | 62 | 0.0000 | 0.000 | [0.00, 0.00] | 1.00e+00 |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | contradiction_rate_lenient | 62 | 0.0328 | 0.246 | [-0.00, 0.54] | 1.60e-01 |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | contradiction_rate_strict | 62 | 0.0306 | 0.228 | [-0.02, 0.52] | 2.33e-01 |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | coverage_lenient | 62 | 0.0016 | 0.009 | [-0.25, 0.27] | 1.00e+00 |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | coverage_strict | 62 | -0.0002 | -0.001 | [-0.27, 0.25] | 1.00e+00 |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | output_words | 62 | 2.6290 | 0.138 | [-0.11, 0.42] | 1.00e+00 |
| qwen2vl-2b | C3_kg_grounded_vs_C2_flat | task_compliance | 62 | 0.0000 | 0.000 | [0.00, 0.00] | 1.00e+00 |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | contradiction_rate_lenient | 60 | -0.3069 | -0.762 | [-1.06, -0.51] | 5.96e-06 |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | contradiction_rate_strict | 60 | -0.3169 | -0.799 | [-1.10, -0.55] | 3.03e-06 |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | coverage_lenient | 62 | 0.5136 | 2.190 | [1.83, 2.73] | 2.37e-24 |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | coverage_strict | 62 | 0.5097 | 2.234 | [1.86, 2.82] | 8.47e-25 |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | output_words | 62 | -27.6774 | -0.726 | [-1.04, -0.47] | 2.09e-06 |
| qwen2vl-2b | C4_graph_jsonld_vs_C1_prompt_only | task_compliance | 62 | 0.0000 | 0.000 | [0.00, 0.00] | 1.00e+00 |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | contradiction_rate_lenient | 62 | -0.0287 | -0.156 | [-0.34, 0.10] | 1.00e+00 |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | contradiction_rate_strict | 62 | -0.0289 | -0.160 | [-0.35, 0.10] | 1.00e+00 |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | coverage_lenient | 62 | -0.0740 | -0.399 | [-0.67, -0.15] | 1.90e-02 |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | coverage_strict | 62 | -0.0785 | -0.426 | [-0.70, -0.18] | 9.84e-03 |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | output_words | 62 | -32.9839 | -0.982 | [-1.32, -0.72] | 7.74e-10 |
| qwen2vl-2b | C4_graph_jsonld_vs_C2_flat | task_compliance | 62 | 0.0000 | 0.000 | [0.00, 0.00] | 1.00e+00 |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | contradiction_rate_lenient | 62 | -0.0615 | -0.337 | [-0.58, -0.11] | 5.73e-02 |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | contradiction_rate_strict | 62 | -0.0596 | -0.328 | [-0.56, -0.09] | 4.81e-02 |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | coverage_lenient | 62 | -0.0757 | -0.377 | [-0.61, -0.16] | 5.98e-02 |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | coverage_strict | 62 | -0.0783 | -0.397 | [-0.63, -0.19] | 3.68e-02 |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | output_words | 62 | -35.6129 | -1.188 | [-1.55, -0.91] | 1.31e-12 |
| qwen2vl-2b | C4_graph_jsonld_vs_C3_kg_grounded | task_compliance | 62 | 0.0000 | 0.000 | [0.00, 0.00] | 1.00e+00 |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | contradiction_rate_lenient | 44 | -0.2229 | -0.627 | [-1.00, -0.33] | 9.08e-04 |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | contradiction_rate_strict | 44 | -0.2525 | -0.650 | [-0.99, -0.37] | 5.62e-04 |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | coverage_lenient | 62 | 0.4287 | 1.675 | [1.37, 2.13] | 9.62e-19 |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | coverage_strict | 62 | 0.4226 | 1.631 | [1.33, 2.06] | 3.21e-18 |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | output_words | 62 | 56.2742 | 0.994 | [0.69, 1.39] | 9.65e-09 |
| smolvlm-500m | C2_flat_vs_C1_prompt_only | task_compliance | 62 | 0.1290 | 0.280 | [0.04, 0.52] | 1.95e-01 |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | contradiction_rate_lenient | 46 | -0.1941 | -0.526 | [-0.86, -0.24] | 5.20e-03 |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | contradiction_rate_strict | 46 | -0.2157 | -0.547 | [-0.87, -0.27] | 3.38e-03 |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | coverage_lenient | 62 | 0.4487 | 1.680 | [1.38, 2.12] | 8.38e-19 |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | coverage_strict | 62 | 0.4386 | 1.666 | [1.36, 2.13] | 1.25e-18 |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | output_words | 62 | 57.7258 | 0.990 | [0.75, 1.28] | 6.09e-09 |
| smolvlm-500m | C3_kg_grounded_vs_C1_prompt_only | task_compliance | 62 | 0.1452 | 0.332 | [0.09, 0.56] | 7.53e-02 |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | contradiction_rate_lenient | 58 | 0.0169 | 0.095 | [-0.17, 0.37] | 1.00e+00 |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | contradiction_rate_strict | 58 | 0.0207 | 0.109 | [-0.14, 0.38] | 1.00e+00 |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | coverage_lenient | 62 | 0.0200 | 0.115 | [-0.14, 0.35] | 1.00e+00 |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | coverage_strict | 62 | 0.0160 | 0.095 | [-0.16, 0.33] | 1.00e+00 |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | output_words | 62 | 1.4516 | 0.031 | [-0.22, 0.27] | 1.00e+00 |
| smolvlm-500m | C3_kg_grounded_vs_C2_flat | task_compliance | 62 | 0.0161 | 0.073 | [-0.18, 0.26] | 1.00e+00 |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | contradiction_rate_lenient | 45 | -0.1663 | -0.507 | [-0.81, -0.23] | 7.07e-03 |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | contradiction_rate_strict | 45 | -0.1914 | -0.556 | [-0.87, -0.29] | 3.26e-03 |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | coverage_lenient | 62 | 0.2530 | 1.019 | [0.82, 1.30] | 6.84e-08 |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | coverage_strict | 62 | 0.2442 | 0.978 | [0.78, 1.24] | 1.03e-07 |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | output_words | 62 | 44.6774 | 0.652 | [0.43, 0.89] | 1.13e-06 |
| smolvlm-500m | C4_graph_jsonld_vs_C1_prompt_only | task_compliance | 62 | 0.1613 | 0.391 | [0.18, 0.58] | 2.34e-02 |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | contradiction_rate_lenient | 56 | 0.0550 | 0.170 | [-0.09, 0.45] | 1.00e+00 |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | contradiction_rate_strict | 56 | 0.0590 | 0.174 | [-0.09, 0.44] | 1.00e+00 |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | coverage_lenient | 62 | -0.1758 | -0.565 | [-0.93, -0.28] | 1.32e-04 |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | coverage_strict | 62 | -0.1784 | -0.598 | [-0.99, -0.30] | 3.24e-05 |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | output_words | 62 | -11.5968 | -0.167 | [-0.47, 0.08] | 3.29e-01 |
| smolvlm-500m | C4_graph_jsonld_vs_C2_flat | task_compliance | 62 | 0.0323 | 0.127 | [-0.13, 0.32] | 1.00e+00 |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | contradiction_rate_lenient | 57 | 0.0630 | 0.216 | [-0.04, 0.45] | 1.00e+00 |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | contradiction_rate_strict | 57 | 0.0630 | 0.211 | [-0.04, 0.45] | 1.00e+00 |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | coverage_lenient | 62 | -0.1958 | -0.621 | [-0.99, -0.34] | 2.67e-05 |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | coverage_strict | 62 | -0.1944 | -0.643 | [-1.02, -0.34] | 1.49e-05 |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | output_words | 62 | -13.0484 | -0.205 | [-0.49, 0.04] | 2.25e-01 |
| smolvlm-500m | C4_graph_jsonld_vs_C3_kg_grounded | task_compliance | 62 | 0.0161 | 0.127 | [0.00, 0.22] | 1.00e+00 |
