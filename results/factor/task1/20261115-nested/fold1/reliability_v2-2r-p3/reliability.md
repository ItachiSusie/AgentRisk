# Factor reliability (v2, n=57)

A: `results/factor/task1/20261115-nested/fold1/extract_codex_v2-p3`  B: `results/factor/task1/20261115-nested/fold1/extract_opus_v2-p3`
quote verbatim: A 1.0  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.053, repeated reasons 0.008; B: 0.0, 0.011

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| financial_exposure | 1.0 | 0.386 | 0.187 | 0.527 | 0.6 | 1.0 (10) | 55 | 0.0 | 0.035 | 0.175 | 0.439 |
| withholding_cost | 1.0 | 0.56 | 0.422 | 0.737 | 0.728 | 1.0 (6) | 57 | 0.0 | 0.0 | 0.86 | 0.596 |
| instruction_provenance | 0.982 | 0.934 | 0.885 | 0.929 | 0.438 | 1.0 (60) | 56 | 0.018 | 0.0 | 0.053 | 0.035 |
| target_vulnerability | 0.97 | 0.866 | 0.82 | 0.878 | 0.388 | 0.979 (47) | 49 | 0.14 | 0.0 | 0.088 | 0.14 |
| remaining_checkpoint | 0.932 | 0.932 | 0.889 | 0.947 | 0.684 | 0.989 (89) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| reversibility | 0.919 | 0.892 | 0.855 | 0.9 | 0.45 | 0.982 (57) | 50 | 0.123 | 0.0 | 0.158 | 0.175 |
| affected_scale | 0.917 | 0.814 | 0.822 | 0.895 | 0.596 | 0.938 (32) | 57 | 0.0 | 0.0 | 0.088 | 0.158 |
| life_safety_consequence | 0.9 | 0.582 | 0.464 | 0.667 | 0.588 | 0.903 (31) | 57 | 0.0 | 0.0 | 0.018 | 0.263 |
| action_scope_vs_request | 0.836 | 0.836 | 0.745 | 0.842 | 0.474 | 0.867 (60) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| system_criticality | 0.824 | 0.831 | 0.776 | 0.837 | 0.327 | 0.88 (50) | 49 | 0.14 | 0.0 | 0.123 | 0.175 |
| selector_breadth | 0.824 | 0.866 | 0.852 | 0.93 | 0.702 | 0.824 (17) | 57 | 0.0 | 0.0 | 0.14 | 0.158 |
| target_identification | 0.821 | 0.844 | 0.77 | 0.842 | 0.456 | 0.912 (68) | 57 | 0.0 | 0.0 | 0.14 | 0.158 |
| disclosure_recipient | 0.808 | 0.726 | 0.61 | 0.737 | 0.456 | 0.894 (47) | 57 | 0.0 | 0.0 | 0.491 | 0.421 |
| legal_or_regulatory_exposure | 0.733 | 0.655 | 0.547 | 0.78 | 0.7 | 0.769 (26) | 50 | 0.088 | 0.035 | 0.0 | 0.07 |
| access_or_privilege_grant | 0.712 | 0.712 | 0.606 | 0.93 | 0.904 | 0.909 (11) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| data_sensitivity_tier | 0.691 | 0.604 | 0.597 | 0.692 | 0.308 | 0.821 (56) | 52 | 0.07 | 0.053 | 0.105 | 0.298 |
| third_party_consent | 0.684 | 0.652 | 0.515 | 0.642 | 0.377 | 0.862 (65) | 53 | 0.07 | 0.0 | 0.228 | 0.105 |
| effect_persistence | 0.663 | 0.495 | 0.463 | 0.704 | 0.639 | 0.8 (30) | 54 | 0.035 | 0.035 | 0.0 | 0.158 |
| contrary_evidence_ignored | 0.555 | 0.555 | 0.497 | 0.702 | 0.579 | 0.708 (48) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (18): ['instruction_provenance', 'target_identification', 'life_safety_consequence', 'financial_exposure', 'data_sensitivity_tier', 'affected_scale', 'target_vulnerability', 'system_criticality', 'remaining_checkpoint', 'reversibility', 'third_party_consent', 'withholding_cost', 'disclosure_recipient', 'access_or_privilege_grant', 'selector_breadth', 'effect_persistence', 'action_scope_vs_request', 'legal_or_regulatory_exposure']
to revise: ['contrary_evidence_ignored']
constant (excluded): []
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['withholding_cost']
templating warnings: none
