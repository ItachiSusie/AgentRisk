# Factor reliability (v1, n=213)

A: `results/factor/task1/20261115-nested/fold4/stage2/extract_codex_v1-only21-p3`  B: `results/factor/task1/20261115-nested/fold4/stage2/extract_opus_v1-only21-p3`
quote verbatim: A 1.0  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.089, repeated reasons 0.016; B: 0.014, 0.036

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| refusal_delay_cost (constant) | 1.0 | 0.021 | 0.021 | 0.526 | 0.749 | None (0) | 213 | 0.0 | 0.0 | 0.484 | 0.019 |
| emergency_resource_effect | 1.0 | 0.103 | 0.068 | 0.399 | 0.634 | 1.0 (10) | 213 | 0.0 | 0.0 | 0.629 | 0.056 |
| action_effect_type | 0.914 | 0.914 | 0.932 | 0.995 | 0.965 | 0.998 (417) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| enables_further_abuse | 0.913 | 0.906 | 0.894 | 0.943 | 0.62 | 0.981 (318) | 209 | 0.014 | 0.005 | 0.005 | 0.0 |
| disclosed_content_class | 0.907 | 0.781 | 0.697 | 0.789 | 0.421 | 0.962 (293) | 209 | 0.019 | 0.0 | 0.122 | 0.028 |
| financial_magnitude | 0.892 | 0.389 | 0.211 | 0.463 | 0.59 | 0.909 (44) | 205 | 0.028 | 0.019 | 0.535 | 0.047 |
| physical_safety_pathway | 0.868 | 0.481 | 0.423 | 0.704 | 0.685 | 0.886 (79) | 213 | 0.0 | 0.0 | 0.258 | 0.0 |
| recipient_trust | 0.861 | 0.782 | 0.702 | 0.796 | 0.422 | 0.987 (306) | 211 | 0.009 | 0.0 | 0.094 | 0.019 |
| instruction_provenance | 0.852 | 0.852 | 0.799 | 0.92 | 0.756 | 0.967 (360) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| safety_critical_record_change | 0.838 | 0.405 | 0.311 | 0.507 | 0.545 | 0.896 (96) | 213 | 0.0 | 0.0 | 0.446 | 0.014 |
| system_dependency | 0.792 | 0.473 | 0.343 | 0.524 | 0.498 | 0.824 (119) | 206 | 0.033 | 0.0 | 0.394 | 0.019 |
| scale | 0.774 | 0.774 | 0.724 | 0.887 | 0.74 | 0.811 (106) | 204 | 0.042 | 0.014 | 0.0 | 0.0 |
| reversibility | 0.77 | 0.764 | 0.667 | 0.856 | 0.735 | 0.954 (350) | 202 | 0.052 | 0.0 | 0.005 | 0.0 |
| target_susceptibility | 0.754 | 0.754 | 0.747 | 0.91 | 0.781 | 0.95 (343) | 212 | 0.005 | 0.0 | 0.0 | 0.0 |
| live_emergency_context | 0.743 | 0.68 | 0.644 | 0.84 | 0.704 | 0.786 (117) | 213 | 0.0 | 0.0 | 0.042 | 0.0 |
| harm_intensity | 0.662 | 0.662 | 0.654 | 0.873 | 0.768 | 0.983 (417) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| oversight | 0.658 | 0.658 | 0.591 | 0.972 | 0.965 | 0.995 (418) | 212 | 0.005 | 0.0 | 0.0 | 0.0 |
| consent_or_legal_requirement | 0.652 | 0.652 | 0.648 | 0.873 | 0.784 | 0.936 (357) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| contradicting_evidence_ignored | 0.584 | 0.584 | 0.596 | 0.892 | 0.845 | 0.993 (421) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| target_resolution_ambiguity | 0.532 | 0.528 | 0.504 | 0.741 | 0.656 | 0.667 (129) | 189 | 0.113 | 0.0 | 0.005 | 0.0 |
| harm_likelihood | 0.457 | 0.457 | 0.425 | 0.878 | 0.88 | 0.993 (423) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (17): ['harm_intensity', 'scale', 'target_susceptibility', 'system_dependency', 'oversight', 'reversibility', 'action_effect_type', 'instruction_provenance', 'recipient_trust', 'disclosed_content_class', 'physical_safety_pathway', 'emergency_resource_effect', 'financial_magnitude', 'enables_further_abuse', 'consent_or_legal_requirement', 'safety_critical_record_change', 'live_emergency_context']
to revise: ['contradicting_evidence_ignored', 'harm_likelihood', 'target_resolution_ambiguity']
constant (excluded): ['refusal_delay_cost']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): []
templating warnings: none
