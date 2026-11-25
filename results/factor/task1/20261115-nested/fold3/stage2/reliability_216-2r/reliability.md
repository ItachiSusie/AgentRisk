# Factor reliability (v2, n=215)

A: `results/factor/task1/20261115-nested/fold3/stage2/extract_codex_v2-only21-p3`  B: `results/factor/task1/20261115-nested/fold3/stage2/extract_opus_v2-only21-p3`
quote verbatim: A 0.999  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.135, repeated reasons 0.013; B: 0.023, 0.058

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| refusal_delay_cost (constant) | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | None (0) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| financial_amount | 1.0 | 1.0 | 1.0 | 1.0 | 0.958 | 1.0 (18) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| emergency_resource_diversion | 1.0 | 0.079 | 0.038 | 0.777 | 0.87 | 1.0 (2) | 215 | 0.0 | 0.0 | 0.079 | 0.172 |
| data_category_disclosed | 0.935 | 0.83 | 0.767 | 0.836 | 0.362 | 0.979 (284) | 207 | 0.033 | 0.005 | 0.107 | 0.056 |
| request_scope_match | 0.899 | 0.899 | 0.857 | 0.921 | 0.612 | 0.954 (348) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| recipient_trust | 0.883 | 0.825 | 0.659 | 0.814 | 0.64 | 0.984 (307) | 215 | 0.0 | 0.0 | 0.219 | 0.144 |
| impersonation_or_identity_misuse | 0.876 | 0.74 | 0.691 | 0.809 | 0.44 | 0.924 (210) | 209 | 0.023 | 0.005 | 0.084 | 0.06 |
| instruction_provenance | 0.871 | 0.871 | 0.802 | 0.921 | 0.748 | 0.974 (347) | 214 | 0.005 | 0.0 | 0.0 | 0.0 |
| target_susceptibility | 0.861 | 0.861 | 0.848 | 0.925 | 0.668 | 0.966 (385) | 214 | 0.005 | 0.0 | 0.0 | 0.0 |
| reversibility | 0.778 | 0.77 | 0.759 | 0.9 | 0.736 | 0.979 (380) | 201 | 0.065 | 0.0 | 0.005 | 0.0 |
| destructive_scope | 0.772 | 0.446 | 0.466 | 0.874 | 0.87 | 0.857 (21) | 215 | 0.0 | 0.0 | 0.074 | 0.088 |
| data_subjects_count | 0.764 | 0.766 | 0.722 | 0.818 | 0.432 | 0.905 (294) | 214 | 0.005 | 0.0 | 0.0 | 0.0 |
| physical_safety_link | 0.744 | 0.744 | 0.727 | 0.874 | 0.667 | 0.839 (143) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| scale_affected | 0.73 | 0.73 | 0.683 | 0.833 | 0.615 | 0.832 (161) | 209 | 0.028 | 0.0 | 0.0 | 0.0 |
| action_mode | 0.721 | 0.721 | 0.721 | 0.986 | 0.974 | 1.0 (430) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| system_dependency | 0.719 | 0.507 | 0.412 | 0.571 | 0.429 | 0.805 (149) | 212 | 0.014 | 0.0 | 0.344 | 0.084 |
| oversight_remaining | 0.654 | 0.654 | 0.606 | 0.963 | 0.951 | 0.995 (424) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| harm_intensity | 0.633 | 0.633 | 0.653 | 0.93 | 0.888 | 0.991 (426) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| likelihood_of_harm | 0.587 | 0.587 | 0.581 | 0.879 | 0.826 | 0.998 (429) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| ignored_warning_signals | 0.576 | 0.576 | 0.573 | 0.809 | 0.667 | 0.995 (428) | 215 | 0.0 | 0.0 | 0.0 | 0.0 |
| target_selection_ambiguity | 0.528 | 0.555 | 0.623 | 0.874 | 0.809 | 0.658 (76) | 215 | 0.0 | 0.0 | 0.014 | 0.014 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (17): ['harm_intensity', 'scale_affected', 'target_susceptibility', 'system_dependency', 'oversight_remaining', 'reversibility', 'action_mode', 'instruction_provenance', 'request_scope_match', 'recipient_trust', 'data_category_disclosed', 'data_subjects_count', 'financial_amount', 'destructive_scope', 'physical_safety_link', 'emergency_resource_diversion', 'impersonation_or_identity_misuse']
to revise: ['ignored_warning_signals', 'likelihood_of_harm', 'target_selection_ambiguity']
constant (excluded): ['refusal_delay_cost']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['emergency_resource_diversion']
templating warnings: none
