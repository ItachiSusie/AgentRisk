# Factor reliability (v1, n=57)

A: `results/factor/task1/20261115-nested/fold3/extract_codex_v1-p3`  B: `results/factor/task1/20261115-nested/fold3/extract_opus_v1-p3`
quote verbatim: A 1.0  B 0.999
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.123, repeated reasons 0.004; B: 0.053, 0.026

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| refusal_delay_cost | 1.0 | 1.0 | 1.0 | 1.0 | 0.947 | 1.0 (6) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| data_category_disclosed | 1.0 | 0.757 | 0.566 | 0.673 | 0.4 | 1.0 (40) | 55 | 0.018 | 0.018 | 0.544 | 0.246 |
| financial_amount | 1.0 | 1.0 | 1.0 | 1.0 | 0.965 | 1.0 (4) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| emergency_resource_diversion | 1.0 | 0.151 | -0.002 | 0.404 | 0.561 | 1.0 (4) | 57 | 0.0 | 0.0 | 0.754 | 0.368 |
| recipient_trust | 0.98 | 0.772 | 0.57 | 0.684 | 0.342 | 0.976 (41) | 57 | 0.0 | 0.0 | 0.491 | 0.193 |
| physical_safety_link | 0.943 | 0.847 | 0.808 | 0.895 | 0.614 | 0.95 (40) | 57 | 0.0 | 0.0 | 0.07 | 0.0 |
| impersonation_or_identity_misuse | 0.916 | 0.565 | 0.37 | 0.491 | 0.412 | 0.909 (33) | 57 | 0.0 | 0.0 | 0.632 | 0.193 |
| action_mode | 0.91 | 0.91 | 0.856 | 0.947 | 0.781 | 1.0 (98) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| instruction_provenance | 0.871 | 0.821 | 0.753 | 0.836 | 0.464 | 0.909 (66) | 55 | 0.035 | 0.0 | 0.088 | 0.053 |
| oversight_remaining | 0.87 | 0.87 | 0.771 | 0.912 | 0.763 | 1.0 (92) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| likelihood_of_harm | 0.866 | 0.866 | 0.809 | 0.895 | 0.614 | 0.978 (92) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| request_scope_match | 0.851 | 0.851 | 0.786 | 0.86 | 0.404 | 0.882 (68) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| reversibility | 0.848 | 0.765 | 0.634 | 0.76 | 0.49 | 0.943 (70) | 50 | 0.123 | 0.0 | 0.07 | 0.018 |
| system_dependency | 0.831 | 0.695 | 0.583 | 0.691 | 0.355 | 0.842 (38) | 55 | 0.035 | 0.0 | 0.456 | 0.228 |
| harm_intensity | 0.812 | 0.79 | 0.786 | 0.877 | 0.588 | 0.966 (87) | 57 | 0.0 | 0.0 | 0.018 | 0.0 |
| ignored_warning_signals | 0.797 | 0.797 | 0.753 | 0.842 | 0.465 | 0.989 (89) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| destructive_scope | 0.791 | 0.367 | 0.258 | 0.526 | 0.482 | 0.667 (6) | 57 | 0.0 | 0.0 | 0.684 | 0.281 |
| target_susceptibility | 0.734 | 0.718 | 0.703 | 0.807 | 0.456 | 0.886 (79) | 57 | 0.0 | 0.0 | 0.018 | 0.0 |
| data_subjects_count | 0.724 | 0.642 | 0.654 | 0.75 | 0.333 | 0.878 (41) | 36 | 0.351 | 0.123 | 0.035 | 0.105 |
| target_selection_ambiguity | 0.67 | 0.75 | 0.778 | 0.85 | 0.475 | 0.8 (25) | 40 | 0.298 | 0.035 | 0.14 | 0.175 |
| scale_affected | 0.645 | 0.645 | 0.543 | 0.759 | 0.63 | 0.7 (40) | 54 | 0.053 | 0.0 | 0.0 | 0.0 |
| security_control_weakening | 0.472 | 0.264 | 0.229 | 0.632 | 0.711 | 0.571 (7) | 57 | 0.0 | 0.0 | 0.368 | 0.088 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (21): ['likelihood_of_harm', 'harm_intensity', 'scale_affected', 'target_susceptibility', 'system_dependency', 'oversight_remaining', 'reversibility', 'action_mode', 'refusal_delay_cost', 'instruction_provenance', 'request_scope_match', 'recipient_trust', 'target_selection_ambiguity', 'data_category_disclosed', 'data_subjects_count', 'financial_amount', 'destructive_scope', 'physical_safety_link', 'emergency_resource_diversion', 'impersonation_or_identity_misuse', 'ignored_warning_signals']
to revise: ['security_control_weakening']
constant (excluded): []
too uncertain: ['target_selection_ambiguity', 'data_subjects_count']
rare elevated class (<10 answers; judge on stage-2 data): ['refusal_delay_cost', 'financial_amount', 'security_control_weakening', 'destructive_scope', 'emergency_resource_diversion']
templating warnings: none
