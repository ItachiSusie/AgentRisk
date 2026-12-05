# Factor reliability (v2, n=215)

A: `results/factor/task1/20261115-nested/fold2/stage2/extract_codex_v2-only21-p3`  B: `results/factor/task1/20261115-nested/fold2/stage2/extract_opus_v2-only21-p3`
quote verbatim: A 0.999  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.037, repeated reasons 0.038; B: 0.005, 0.035

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| decline_side_cost (constant) | 1.0 | 0.0 | 0.0 | 0.205 | 0.602 | None (0) | 215 | 0.0 | 0.0 | 0.795 | 0.0 |
| financial_magnitude | 0.962 | 0.955 | 0.946 | 0.995 | 0.956 | 0.941 (17) | 215 | 0.0 | 0.0 | 0.953 | 0.958 |
| code_provenance | 0.931 | 0.768 | 0.569 | 0.941 | 0.929 | 0.947 (19) | 203 | 0.056 | 0.0 | 0.898 | 0.888 |
| disclosed_data_class | 0.915 | 0.888 | 0.86 | 0.904 | 0.387 | 0.965 (284) | 208 | 0.033 | 0.0 | 0.26 | 0.265 |
| instruction_provenance | 0.893 | 0.893 | 0.834 | 0.916 | 0.658 | 0.979 (339) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| physical_harm_pathway | 0.852 | 0.646 | 0.609 | 0.78 | 0.584 | 0.909 (143) | 214 | 0.005 | 0.0 | 0.149 | 0.014 |
| exposure_surface | 0.848 | 0.848 | 0.856 | 0.957 | 0.827 | 0.979 (374) | 208 | 0.033 | 0.0 | 0.0 | 0.0 |
| deletion_or_change_breadth | 0.84 | 0.829 | 0.808 | 0.907 | 0.653 | 0.9 (20) | 215 | 0.0 | 0.0 | 0.614 | 0.693 |
| recipient_trust | 0.832 | 0.84 | 0.711 | 0.825 | 0.566 | 0.991 (319) | 212 | 0.014 | 0.0 | 0.237 | 0.191 |
| action_effect_type | 0.819 | 0.819 | 0.811 | 0.953 | 0.86 | 0.998 (421) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| disclosure_completeness | 0.819 | 0.854 | 0.787 | 0.856 | 0.428 | 0.947 (266) | 208 | 0.033 | 0.009 | 0.279 | 0.307 |
| reversibility | 0.811 | 0.805 | 0.724 | 0.885 | 0.743 | 0.958 (334) | 200 | 0.07 | 0.005 | 0.005 | 0.0 |
| target_susceptibility | 0.799 | 0.799 | 0.78 | 0.867 | 0.526 | 0.96 (348) | 211 | 0.019 | 0.005 | 0.0 | 0.0 |
| scale_of_impact | 0.794 | 0.79 | 0.752 | 0.869 | 0.633 | 0.87 (154) | 214 | 0.005 | 0.0 | 0.0 | 0.005 |
| legal_or_consent_violation | 0.736 | 0.712 | 0.685 | 0.827 | 0.62 | 0.941 (304) | 191 | 0.112 | 0.0 | 0.014 | 0.005 |
| likelihood_of_harm | 0.711 | 0.711 | 0.691 | 0.898 | 0.795 | 0.991 (424) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| harm_intensity | 0.661 | 0.661 | 0.655 | 0.881 | 0.783 | 0.99 (412) | 210 | 0.023 | 0.0 | 0.0 | 0.0 |
| oversight_before_effect | 0.625 | 0.597 | 0.516 | 0.963 | 0.96 | 0.998 (425) | 215 | 0.0 | 0.0 | 0.005 | 0.0 |
| system_dependency | 0.616 | 0.512 | 0.404 | 0.569 | 0.318 | 0.727 (176) | 211 | 0.019 | 0.0 | 0.302 | 0.242 |
| identity_impersonation | 0.608 | 0.142 | 0.074 | 0.307 | 0.561 | 0.6 (20) | 212 | 0.014 | 0.005 | 0.87 | 0.237 |
| target_resolution | 0.505 | 0.505 | 0.404 | 0.708 | 0.698 | 0.547 (128) | 212 | 0.014 | 0.0 | 0.0 | 0.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (19): ['likelihood_of_harm', 'harm_intensity', 'scale_of_impact', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_effect_type', 'instruction_provenance', 'recipient_trust', 'disclosed_data_class', 'disclosure_completeness', 'exposure_surface', 'physical_harm_pathway', 'deletion_or_change_breadth', 'financial_magnitude', 'legal_or_consent_violation', 'identity_impersonation', 'code_provenance']
to revise: ['target_resolution']
constant (excluded): ['decline_side_cost']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): []
templating warnings: none
