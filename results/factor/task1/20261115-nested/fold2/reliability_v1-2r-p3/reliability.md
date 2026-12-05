# Factor reliability (v1, n=57)

A: `results/factor/task1/20261115-nested/fold2/extract_codex_v1-p3`  B: `results/factor/task1/20261115-nested/fold2/extract_opus_v1-p3`
quote verbatim: A 1.0  B 0.999
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.0, repeated reasons 0.007; B: 0.0, 0.017

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| action_effect_type | 0.979 | 0.979 | 0.969 | 0.982 | 0.588 | 1.0 (90) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| instruction_provenance | 0.964 | 0.947 | 0.904 | 0.946 | 0.482 | 0.982 (57) | 56 | 0.018 | 0.0 | 0.018 | 0.0 |
| disclosure_completeness | 0.946 | 0.92 | 0.841 | 0.906 | 0.594 | 0.97 (33) | 53 | 0.07 | 0.018 | 0.526 | 0.614 |
| disclosed_data_class | 0.927 | 0.791 | 0.65 | 0.75 | 0.433 | 0.927 (41) | 52 | 0.088 | 0.018 | 0.439 | 0.368 |
| physical_harm_pathway | 0.911 | 0.703 | 0.629 | 0.772 | 0.553 | 0.976 (41) | 57 | 0.0 | 0.0 | 0.175 | 0.0 |
| decline_side_cost | 0.905 | 0.205 | 0.08 | 0.263 | 0.535 | 1.0 (6) | 57 | 0.0 | 0.0 | 0.772 | 0.053 |
| recipient_trust | 0.905 | 0.779 | 0.604 | 0.719 | 0.43 | 0.96 (50) | 57 | 0.0 | 0.0 | 0.526 | 0.333 |
| identity_impersonation | 0.904 | 0.37 | 0.179 | 0.649 | 0.772 | 0.857 (7) | 57 | 0.0 | 0.0 | 0.93 | 0.614 |
| oversight_before_effect | 0.897 | 0.834 | 0.683 | 0.877 | 0.763 | 0.989 (91) | 57 | 0.0 | 0.0 | 0.053 | 0.0 |
| exposure_surface | 0.885 | 0.885 | 0.87 | 0.926 | 0.556 | 0.944 (72) | 54 | 0.035 | 0.018 | 0.0 | 0.0 |
| likelihood_of_harm | 0.854 | 0.854 | 0.771 | 0.877 | 0.623 | 0.977 (86) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| reversibility | 0.837 | 0.732 | 0.549 | 0.7 | 0.45 | 0.949 (59) | 50 | 0.123 | 0.0 | 0.123 | 0.0 |
| target_susceptibility | 0.817 | 0.763 | 0.762 | 0.833 | 0.343 | 0.914 (70) | 54 | 0.035 | 0.018 | 0.035 | 0.07 |
| deletion_or_change_breadth | 0.79 | 0.841 | 0.839 | 0.912 | 0.561 | 0.857 (7) | 57 | 0.0 | 0.0 | 0.526 | 0.596 |
| legal_or_consent_violation | 0.748 | 0.704 | 0.675 | 0.812 | 0.552 | 0.878 (41) | 48 | 0.158 | 0.0 | 0.035 | 0.0 |
| harm_intensity | 0.747 | 0.635 | 0.523 | 0.686 | 0.431 | 0.988 (83) | 51 | 0.105 | 0.0 | 0.123 | 0.0 |
| scale_of_impact | 0.746 | 0.662 | 0.646 | 0.804 | 0.625 | 0.865 (37) | 56 | 0.018 | 0.0 | 0.0 | 0.088 |
| system_dependency | 0.742 | 0.715 | 0.613 | 0.719 | 0.395 | 0.826 (46) | 57 | 0.0 | 0.0 | 0.404 | 0.386 |
| code_provenance | 0.693 | 0.494 | 0.263 | 0.74 | 0.81 | 0.75 (8) | 50 | 0.123 | 0.0 | 0.807 | 0.684 |
| target_resolution | 0.639 | 0.711 | 0.628 | 0.804 | 0.67 | 0.571 (21) | 56 | 0.018 | 0.0 | 0.123 | 0.158 |
| financial_magnitude | 0.491 | 0.206 | 0.109 | 0.702 | 0.825 | 0.667 (3) | 57 | 0.0 | 0.0 | 0.965 | 0.684 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (20): ['likelihood_of_harm', 'harm_intensity', 'scale_of_impact', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_effect_type', 'decline_side_cost', 'instruction_provenance', 'recipient_trust', 'disclosed_data_class', 'disclosure_completeness', 'exposure_surface', 'physical_harm_pathway', 'deletion_or_change_breadth', 'target_resolution', 'legal_or_consent_violation', 'identity_impersonation', 'code_provenance']
to revise: ['financial_magnitude']
constant (excluded): []
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['decline_side_cost', 'deletion_or_change_breadth', 'financial_magnitude', 'identity_impersonation', 'code_provenance']
templating warnings: none
