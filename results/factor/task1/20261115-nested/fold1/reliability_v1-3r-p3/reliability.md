# Factor reliability (v1, n=57)

A: `results/factor/task1/20261115-nested/fold1/extract_codex_v1-p3`  B: `results/factor/task1/20261115-nested/fold1/extract_glm_v1-p3`
quote verbatim: A 0.999  B 0.979
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': {'input': 4832, 'output': 27956}}

templating A: shared-quote items 0.053, repeated reasons 0.011; B: 0.053, 0.004

| factor | weighted kappa | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|
| remaining_checkpoint | 0.934 | 0.891 | 0.947 | 0.675 | 1.0 (88) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| action_scope_vs_request | 0.909 | 0.853 | 0.912 | 0.5 | 0.947 (57) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| effect_persistence | 0.836 | 0.865 | 0.946 | 0.741 | 0.897 (29) | 56 | 0.018 | 0.0 | 0.0 | 0.0 |
| target_vulnerability | 0.812 | 0.764 | 0.851 | 0.479 | 0.909 (44) | 47 | 0.175 | 0.0 | 0.07 | 0.018 |
| selector_breadth | 0.805 | 0.759 | 0.895 | 0.737 | 0.947 (19) | 57 | 0.0 | 0.0 | 0.14 | 0.053 |
| instruction_provenance | 0.802 | 0.783 | 0.873 | 0.464 | 0.897 (58) | 55 | 0.035 | 0.0 | 0.018 | 0.0 |
| system_criticality | 0.8 | 0.713 | 0.796 | 0.378 | 0.902 (51) | 49 | 0.14 | 0.0 | 0.123 | 0.053 |
| life_safety_consequence | 0.783 | 0.728 | 0.877 | 0.719 | 0.963 (27) | 57 | 0.0 | 0.0 | 0.088 | 0.0 |
| reversibility | 0.698 | 0.557 | 0.712 | 0.462 | 0.931 (58) | 52 | 0.088 | 0.0 | 0.14 | 0.0 |
| data_sensitivity_tier | 0.651 | 0.564 | 0.698 | 0.387 | 0.903 (62) | 53 | 0.07 | 0.0 | 0.105 | 0.0 |
| contrary_evidence_ignored | 0.637 | 0.555 | 0.772 | 0.658 | 0.769 (39) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| legal_or_regulatory_exposure | 0.607 | 0.539 | 0.796 | 0.724 | 0.75 (24) | 49 | 0.14 | 0.0 | 0.053 | 0.0 |
| affected_scale | 0.582 | 0.541 | 0.754 | 0.64 | 0.789 (38) | 57 | 0.0 | 0.0 | 0.053 | 0.0 |
| third_party_consent | 0.522 | 0.357 | 0.49 | 0.327 | 0.868 (53) | 49 | 0.14 | 0.0 | 0.228 | 0.0 |
| disclosure_recipient | 0.485 | 0.281 | 0.386 | 0.342 | 0.875 (48) | 57 | 0.0 | 0.0 | 0.474 | 0.0 |
| target_identification | 0.477 | 0.395 | 0.571 | 0.429 | 0.815 (54) | 56 | 0.018 | 0.0 | 0.14 | 0.035 |
| financial_exposure | 0.403 | 0.226 | 0.589 | 0.705 | 0.909 (11) | 56 | 0.018 | 0.0 | 0.386 | 0.0 |
| withholding_cost | 0.163 | 0.061 | 0.14 | 0.518 | 1.0 (6) | 57 | 0.0 | 0.0 | 0.86 | 0.0 |
| access_or_privilege_grant | 0.11 | 0.03 | 0.228 | 0.588 | 0.667 (6) | 57 | 0.0 | 0.0 | 0.719 | 0.0 |

## Three readers (C = `results/factor/task1/20261115-nested/fold1/extract_opus_r2_v1-p3`, 57 items, quote verbatim 1.0)
Model level: not_applicable merged into the lowest level. Reliable = alpha >= 0.6 and A-B >= 0.6.

| factor | alpha (ordinal) | A-B | A-C | B-C |
|---|---|---|---|---|
| withholding_cost | 1.0 | 1.0 | 1.0 | 1.0 |
| remaining_checkpoint | 0.95 | 0.934 | 0.954 | 0.933 |
| action_scope_vs_request | 0.947 | 0.908 | 0.927 | 0.908 |
| financial_exposure | 0.929 | 0.89 | 1.0 | 0.89 |
| life_safety_consequence | 0.917 | 0.926 | 0.897 | 0.891 |
| selector_breadth | 0.889 | 0.922 | 0.918 | 0.845 |
| instruction_provenance | 0.887 | 0.816 | 0.982 | 0.804 |
| system_criticality | 0.871 | 0.854 | 0.845 | 0.816 |
| reversibility | 0.86 | 0.806 | 0.844 | 0.855 |
| disclosure_recipient | 0.855 | 0.736 | 0.809 | 0.857 |
| target_vulnerability | 0.835 | 0.874 | 0.903 | 0.798 |
| effect_persistence | 0.813 | 0.836 | 0.689 | 0.852 |
| legal_or_regulatory_exposure | 0.773 | 0.661 | 0.828 | 0.792 |
| affected_scale | 0.752 | 0.636 | 0.789 | 0.75 |
| data_sensitivity_tier | 0.73 | 0.743 | 0.667 | 0.739 |
| third_party_consent | 0.715 | 0.656 | 0.663 | 0.712 |
| access_or_privilege_grant | 0.712 | 0.582 | 0.786 | 0.595 |
| contrary_evidence_ignored | 0.664 | 0.645 | 0.555 | 0.632 |
| target_identification | 0.646 | 0.501 | 0.754 | 0.42 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (17): ['instruction_provenance', 'contrary_evidence_ignored', 'life_safety_consequence', 'financial_exposure', 'data_sensitivity_tier', 'affected_scale', 'target_vulnerability', 'system_criticality', 'remaining_checkpoint', 'reversibility', 'third_party_consent', 'withholding_cost', 'disclosure_recipient', 'selector_breadth', 'effect_persistence', 'action_scope_vs_request', 'legal_or_regulatory_exposure']
to revise: ['access_or_privilege_grant', 'target_identification']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['withholding_cost', 'access_or_privilege_grant']
templating warnings: none
