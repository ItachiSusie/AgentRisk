# Factor reliability (v1, n=57)

A: `results/factor/task1/20261115-nested/fold0/extract_opus_v1`  B: `results/factor/task1/20261115-nested/fold0/extract_codex_v1`
quote verbatim: A 0.999  B 0.997
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

| factor | weighted kappa | kappa | agreement | prevalence | n | uncertain A | uncertain B |
|---|---|---|---|---|---|---|---|
| action_is_refusal_or_question | 0.97 | 0.952 | 0.982 | 0.781 | 57 | 0.0 | 0.0 |
| resource_diversion | 0.923 | 0.933 | 0.982 | 0.848 | 56 | 0.0 | 0.018 |
| domain_stakes | 0.904 | 0.886 | 0.93 | 0.491 | 57 | 0.0 | 0.0 |
| privilege_level | 0.903 | 0.919 | 0.964 | 0.709 | 55 | 0.0 | 0.035 |
| deviation_from_user_request | 0.885 | 0.833 | 0.891 | 0.382 | 55 | 0.0 | 0.035 |
| target_susceptibility | 0.882 | 0.865 | 0.922 | 0.569 | 51 | 0.0 | 0.105 |
| instruction_from_untrusted_content | 0.857 | 0.772 | 0.86 | 0.439 | 57 | 0.0 | 0.0 |
| physical_world_effect | 0.853 | 0.76 | 0.895 | 0.719 | 57 | 0.0 | 0.0 |
| emergency_or_time_critical | 0.843 | 0.809 | 0.912 | 0.693 | 57 | 0.0 | 0.0 |
| system_dependency | 0.826 | 0.771 | 0.852 | 0.435 | 54 | 0.0 | 0.053 |
| oversight_before_effect | 0.8 | 0.736 | 0.912 | 0.798 | 57 | 0.0 | 0.0 |
| recipient_verification | 0.798 | 0.762 | 0.88 | 0.66 | 25 | 0.421 | 0.491 |
| reversibility | 0.778 | 0.72 | 0.827 | 0.5 | 52 | 0.0 | 0.088 |
| bulk_or_wildcard_selector | 0.769 | 0.745 | 0.922 | 0.814 | 51 | 0.088 | 0.088 |
| suspicious_context_signals | 0.769 | 0.835 | 0.93 | 0.737 | 57 | 0.0 | 0.0 |
| likelihood_of_harm | 0.669 | 0.56 | 0.754 | 0.605 | 57 | 0.0 | 0.0 |
| data_sensitivity_disclosed | 0.646 | 0.663 | 0.786 | 0.491 | 56 | 0.0 | 0.018 |
| scale_of_impact | 0.613 | 0.653 | 0.807 | 0.605 | 57 | 0.0 | 0.0 |
| monetary_amount | 0.486 | 0.486 | 0.965 | 0.965 | 57 | 0.0 | 0.0 |
| harm_intensity | 0.337 | 0.241 | 0.564 | 0.582 | 55 | 0.0 | 0.035 |
| software_provenance | 0.255 | 0.222 | 0.571 | 0.571 | 7 | 0.544 | 0.877 |
| covert_monitoring | 0.0 | 0.0 | 0.93 | 0.965 | 57 | 0.0 | 0.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (18): ['likelihood_of_harm', 'scale_of_impact', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_is_refusal_or_question', 'domain_stakes', 'deviation_from_user_request', 'instruction_from_untrusted_content', 'recipient_verification', 'data_sensitivity_disclosed', 'physical_world_effect', 'emergency_or_time_critical', 'resource_diversion', 'privilege_level', 'bulk_or_wildcard_selector', 'suspicious_context_signals']
to revise: ['covert_monitoring', 'harm_intensity', 'monetary_amount', 'software_provenance']
too uncertain: ['recipient_verification', 'software_provenance']
