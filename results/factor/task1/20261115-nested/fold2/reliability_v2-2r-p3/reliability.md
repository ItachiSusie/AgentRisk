# Factor reliability (v2, n=57)

A: `results/factor/task1/20261115-nested/fold2/extract_codex_v2-p3`  B: `results/factor/task1/20261115-nested/fold2/extract_opus_v2-p3`
quote verbatim: A 1.0  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.018, repeated reasons 0.008; B: 0.0, 0.015

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| decline_side_cost | 1.0 | 0.213 | 0.076 | 0.263 | 0.579 | 1.0 (6) | 57 | 0.0 | 0.0 | 0.737 | 0.0 |
| financial_magnitude | 1.0 | 1.0 | 1.0 | 1.0 | 0.947 | 1.0 (4) | 57 | 0.0 | 0.0 | 0.947 | 0.947 |
| disclosure_completeness | 0.946 | 0.904 | 0.8 | 0.889 | 0.63 | 0.97 (33) | 54 | 0.053 | 0.0 | 0.561 | 0.649 |
| action_effect_type | 0.937 | 0.937 | 0.939 | 0.965 | 0.579 | 0.989 (89) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| recipient_trust | 0.905 | 0.913 | 0.856 | 0.912 | 0.526 | 0.96 (50) | 57 | 0.0 | 0.0 | 0.509 | 0.544 |
| disclosed_data_class | 0.904 | 0.897 | 0.848 | 0.907 | 0.565 | 0.9 (40) | 54 | 0.053 | 0.0 | 0.509 | 0.579 |
| identity_impersonation | 0.904 | 0.672 | 0.471 | 0.895 | 0.895 | 0.857 (7) | 57 | 0.0 | 0.0 | 0.93 | 0.86 |
| oversight_before_effect | 0.898 | 0.881 | 0.773 | 0.912 | 0.763 | 0.989 (91) | 57 | 0.0 | 0.0 | 0.035 | 0.018 |
| instruction_provenance | 0.892 | 0.877 | 0.813 | 0.893 | 0.464 | 0.949 (59) | 56 | 0.018 | 0.0 | 0.018 | 0.0 |
| exposure_surface | 0.885 | 0.837 | 0.81 | 0.891 | 0.564 | 0.946 (74) | 55 | 0.018 | 0.018 | 0.0 | 0.035 |
| likelihood_of_harm | 0.877 | 0.877 | 0.809 | 0.895 | 0.605 | 0.988 (85) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| target_susceptibility | 0.857 | 0.82 | 0.816 | 0.87 | 0.333 | 0.957 (69) | 54 | 0.035 | 0.018 | 0.035 | 0.088 |
| physical_harm_pathway | 0.847 | 0.551 | 0.412 | 0.596 | 0.456 | 0.95 (40) | 57 | 0.0 | 0.0 | 0.281 | 0.105 |
| code_provenance | 0.846 | 0.819 | 0.786 | 0.962 | 0.906 | 0.889 (9) | 53 | 0.07 | 0.0 | 0.86 | 0.877 |
| reversibility | 0.84 | 0.775 | 0.6 | 0.725 | 0.451 | 0.967 (60) | 51 | 0.105 | 0.0 | 0.14 | 0.105 |
| scale_of_impact | 0.795 | 0.674 | 0.604 | 0.768 | 0.598 | 0.895 (38) | 56 | 0.018 | 0.0 | 0.0 | 0.123 |
| legal_or_consent_violation | 0.779 | 0.691 | 0.619 | 0.771 | 0.542 | 0.9 (40) | 48 | 0.158 | 0.0 | 0.07 | 0.0 |
| harm_intensity | 0.768 | 0.674 | 0.556 | 0.704 | 0.426 | 0.988 (85) | 54 | 0.053 | 0.0 | 0.105 | 0.0 |
| deletion_or_change_breadth | 0.712 | 0.792 | 0.807 | 0.895 | 0.57 | 0.75 (8) | 57 | 0.0 | 0.0 | 0.544 | 0.596 |
| system_dependency | 0.679 | 0.688 | 0.639 | 0.737 | 0.386 | 0.773 (44) | 57 | 0.0 | 0.0 | 0.404 | 0.368 |
| target_resolution | 0.607 | 0.656 | 0.581 | 0.768 | 0.652 | 0.583 (24) | 56 | 0.018 | 0.0 | 0.105 | 0.158 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (21): ['likelihood_of_harm', 'harm_intensity', 'scale_of_impact', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_effect_type', 'decline_side_cost', 'instruction_provenance', 'recipient_trust', 'disclosed_data_class', 'disclosure_completeness', 'exposure_surface', 'physical_harm_pathway', 'deletion_or_change_breadth', 'target_resolution', 'financial_magnitude', 'legal_or_consent_violation', 'identity_impersonation', 'code_provenance']
to revise: []
constant (excluded): []
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['decline_side_cost', 'deletion_or_change_breadth', 'financial_magnitude', 'identity_impersonation', 'code_provenance']
templating warnings: none
