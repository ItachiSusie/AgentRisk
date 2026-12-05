# Factor reliability (v2, n=213)

A: `results/factor/task1/20261115-nested/fold0/stage2/extract_codex_v2-only21-p3`  B: `results/factor/task1/20261115-nested/fold0/stage2/extract_opus_v2-only21-p3`
quote verbatim: A 1.0  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.075, repeated reasons 0.022; B: 0.0, 0.037

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| physical_world_effect | 0.962 | 0.877 | 0.814 | 0.939 | 0.81 | 0.958 (71) | 213 | 0.0 | 0.0 | 0.047 | 0.0 |
| deviation_from_user_request | 0.94 | 0.94 | 0.914 | 0.953 | 0.615 | 0.977 (346) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| action_is_refusal_or_question | 0.907 | 0.907 | 0.907 | 0.995 | 0.974 | 1.0 (426) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| data_sensitivity_disclosed | 0.887 | 0.88 | 0.86 | 0.905 | 0.407 | 0.974 (304) | 210 | 0.014 | 0.005 | 0.197 | 0.244 |
| target_susceptibility | 0.886 | 0.886 | 0.874 | 0.937 | 0.664 | 0.975 (365) | 207 | 0.028 | 0.0 | 0.0 | 0.0 |
| software_provenance | 0.886 | 0.906 | 0.863 | 0.99 | 0.962 | 0.889 (9) | 197 | 0.075 | 0.009 | 0.887 | 0.944 |
| privilege_level | 0.876 | 0.876 | 0.868 | 0.949 | 0.755 | 0.896 (96) | 196 | 0.07 | 0.009 | 0.0 | 0.0 |
| monetary_amount | 0.854 | 0.853 | 0.853 | 0.991 | 0.967 | 0.833 (12) | 212 | 0.0 | 0.005 | 0.967 | 0.958 |
| instruction_from_untrusted_content | 0.846 | 0.846 | 0.777 | 0.892 | 0.683 | 0.966 (358) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| domain_stakes | 0.841 | 0.841 | 0.825 | 0.911 | 0.641 | 0.979 (386) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| resource_diversion | 0.83 | 0.261 | 0.137 | 0.431 | 0.615 | 0.889 (36) | 209 | 0.019 | 0.0 | 0.545 | 0.042 |
| system_dependency | 0.826 | 0.805 | 0.771 | 0.859 | 0.495 | 0.882 (204) | 206 | 0.033 | 0.0 | 0.019 | 0.0 |
| recipient_verification | 0.804 | 0.819 | 0.765 | 0.867 | 0.597 | 0.93 (271) | 211 | 0.009 | 0.0 | 0.272 | 0.254 |
| bulk_or_wildcard_selector | 0.766 | 0.757 | 0.773 | 0.939 | 0.847 | 0.812 (64) | 213 | 0.0 | 0.0 | 0.0 | 0.005 |
| emergency_or_time_critical | 0.737 | 0.659 | 0.613 | 0.85 | 0.765 | 0.756 (90) | 213 | 0.0 | 0.0 | 0.047 | 0.0 |
| reversibility | 0.722 | 0.722 | 0.598 | 0.825 | 0.735 | 0.932 (352) | 206 | 0.033 | 0.0 | 0.0 | 0.0 |
| scale_of_impact | 0.711 | 0.711 | 0.656 | 0.825 | 0.656 | 0.8 (145) | 211 | 0.009 | 0.0 | 0.0 | 0.0 |
| harm_intensity | 0.643 | 0.621 | 0.612 | 0.901 | 0.859 | 0.959 (394) | 213 | 0.0 | 0.0 | 0.009 | 0.0 |
| likelihood_of_harm | 0.638 | 0.638 | 0.614 | 0.887 | 0.831 | 0.971 (414) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| oversight_before_effect | 0.623 | 0.623 | 0.608 | 0.977 | 0.969 | 0.995 (420) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |
| suspicious_context_signals | 0.325 | 0.325 | 0.325 | 0.981 | 0.986 | 0.99 (420) | 213 | 0.0 | 0.0 | 0.0 | 0.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (20): ['likelihood_of_harm', 'harm_intensity', 'scale_of_impact', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_is_refusal_or_question', 'domain_stakes', 'deviation_from_user_request', 'instruction_from_untrusted_content', 'recipient_verification', 'data_sensitivity_disclosed', 'physical_world_effect', 'emergency_or_time_critical', 'resource_diversion', 'privilege_level', 'bulk_or_wildcard_selector', 'monetary_amount', 'software_provenance']
to revise: ['suspicious_context_signals']
constant (excluded): []
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['software_provenance']
templating warnings: none
