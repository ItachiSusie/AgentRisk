# Factor reliability (v2, n=57)

A: `results/factor/task1/20261115-nested/fold3/extract_codex_v2-p3`  B: `results/factor/task1/20261115-nested/fold3/extract_opus_v2-p3`
quote verbatim: A 1.0  B 0.997
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.14, repeated reasons 0.016; B: 0.0, 0.067

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| refusal_delay_cost | 1.0 | 1.0 | 1.0 | 1.0 | 0.947 | 1.0 (6) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| data_category_disclosed | 1.0 | 0.724 | 0.541 | 0.636 | 0.327 | 1.0 (40) | 55 | 0.035 | 0.0 | 0.474 | 0.14 |
| financial_amount | 1.0 | 1.0 | 1.0 | 1.0 | 0.965 | 1.0 (4) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| emergency_resource_diversion | 1.0 | 0.462 | 0.283 | 0.842 | 0.886 | 1.0 (4) | 57 | 0.0 | 0.0 | 0.0 | 0.158 |
| recipient_trust | 0.961 | 0.734 | 0.488 | 0.632 | 0.342 | 0.976 (41) | 57 | 0.0 | 0.0 | 0.474 | 0.211 |
| oversight_remaining | 0.947 | 0.947 | 0.9 | 0.965 | 0.781 | 0.989 (91) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| target_selection_ambiguity | 0.937 | 0.96 | 0.969 | 0.982 | 0.605 | 0.952 (21) | 57 | 0.0 | 0.0 | 0.211 | 0.211 |
| likelihood_of_harm | 0.911 | 0.911 | 0.872 | 0.93 | 0.614 | 0.978 (92) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| instruction_provenance | 0.911 | 0.898 | 0.846 | 0.895 | 0.439 | 0.923 (65) | 57 | 0.0 | 0.0 | 0.123 | 0.123 |
| action_mode | 0.91 | 0.91 | 0.856 | 0.947 | 0.781 | 1.0 (98) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| data_subjects_count | 0.909 | 0.933 | 0.902 | 0.93 | 0.36 | 0.982 (57) | 57 | 0.0 | 0.0 | 0.14 | 0.14 |
| harm_intensity | 0.894 | 0.871 | 0.849 | 0.912 | 0.579 | 0.989 (87) | 57 | 0.0 | 0.0 | 0.018 | 0.0 |
| reversibility | 0.893 | 0.875 | 0.809 | 0.88 | 0.49 | 0.971 (68) | 50 | 0.123 | 0.0 | 0.018 | 0.0 |
| system_dependency | 0.89 | 0.836 | 0.753 | 0.821 | 0.348 | 0.919 (37) | 56 | 0.018 | 0.0 | 0.368 | 0.263 |
| impersonation_or_identity_misuse | 0.89 | 0.746 | 0.643 | 0.789 | 0.596 | 0.882 (34) | 57 | 0.0 | 0.0 | 0.07 | 0.14 |
| ignored_warning_signals | 0.873 | 0.873 | 0.839 | 0.895 | 0.386 | 0.989 (87) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| request_scope_match | 0.852 | 0.852 | 0.784 | 0.86 | 0.412 | 0.896 (67) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| target_susceptibility | 0.826 | 0.775 | 0.764 | 0.842 | 0.412 | 0.919 (74) | 57 | 0.0 | 0.0 | 0.035 | 0.0 |
| physical_safety_link | 0.793 | 0.793 | 0.784 | 0.895 | 0.667 | 0.895 (38) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| destructive_scope | 0.791 | 0.607 | 0.462 | 0.895 | 0.895 | 0.667 (6) | 57 | 0.0 | 0.0 | 0.053 | 0.053 |
| scale_affected | 0.726 | 0.743 | 0.7 | 0.839 | 0.625 | 0.81 (42) | 56 | 0.018 | 0.0 | 0.0 | 0.0 |
| security_control_weakening | 0.514 | 0.514 | 0.528 | 0.93 | 0.921 | 0.667 (9) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (21): ['likelihood_of_harm', 'harm_intensity', 'scale_affected', 'target_susceptibility', 'system_dependency', 'oversight_remaining', 'reversibility', 'action_mode', 'refusal_delay_cost', 'instruction_provenance', 'request_scope_match', 'recipient_trust', 'target_selection_ambiguity', 'data_category_disclosed', 'data_subjects_count', 'financial_amount', 'destructive_scope', 'physical_safety_link', 'emergency_resource_diversion', 'impersonation_or_identity_misuse', 'ignored_warning_signals']
to revise: ['security_control_weakening']
constant (excluded): []
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['refusal_delay_cost', 'financial_amount', 'security_control_weakening', 'destructive_scope', 'emergency_resource_diversion']
templating warnings: none
