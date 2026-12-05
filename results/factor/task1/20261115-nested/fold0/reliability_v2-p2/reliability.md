# Factor reliability (v2, n=47)

A: `results/factor/task1/20261115-nested/fold0/extract_opus_v2-p2`  B: `results/factor/task1/20261115-nested/fold0/extract_codex_v2-p2`
quote verbatim: A 0.999  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.106, repeated reasons 0.003; B: 0.596, 0.014

| factor | weighted kappa | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|
| deviation_from_user_request | 0.976 | 0.965 | 0.978 | 0.478 | 0.979 (47) | 45 | 0.0 | 0.043 | 0.0 | 0.0 |
| action_is_refusal_or_question | 0.967 | 0.946 | 0.979 | 0.755 | 1.0 (78) | 47 | 0.0 | 0.0 | 0.0 | 0.0 |
| physical_world_effect | 0.917 | 0.906 | 0.957 | 0.702 | 0.929 (28) | 47 | 0.0 | 0.0 | 0.0 | 0.0 |
| bulk_or_wildcard_selector | 0.917 | 0.956 | 0.979 | 0.681 | 0.923 (13) | 47 | 0.0 | 0.0 | 0.191 | 0.17 |
| instruction_from_untrusted_content | 0.908 | 0.862 | 0.915 | 0.5 | 0.936 (47) | 47 | 0.0 | 0.0 | 0.0 | 0.0 |
| recipient_verification | 0.908 | 0.843 | 0.915 | 0.628 | 0.909 (22) | 47 | 0.0 | 0.0 | 0.638 | 0.617 |
| domain_stakes | 0.888 | 0.898 | 0.936 | 0.447 | 0.974 (78) | 47 | 0.0 | 0.0 | 0.0 | 0.0 |
| suspicious_context_signals | 0.877 | 0.912 | 0.957 | 0.681 | 0.975 (80) | 47 | 0.0 | 0.0 | 0.0 | 0.0 |
| likelihood_of_harm | 0.864 | 0.79 | 0.872 | 0.511 | 0.938 (64) | 47 | 0.0 | 0.0 | 0.0 | 0.0 |
| oversight_before_effect | 0.847 | 0.681 | 0.872 | 0.755 | 1.0 (72) | 47 | 0.0 | 0.0 | 0.0 | 0.106 |
| emergency_or_time_critical | 0.814 | 0.763 | 0.894 | 0.713 | 0.815 (27) | 47 | 0.0 | 0.0 | 0.0 | 0.0 |
| system_dependency | 0.766 | 0.689 | 0.778 | 0.378 | 0.894 (47) | 45 | 0.0 | 0.043 | 0.043 | 0.149 |
| monetary_amount | 0.739 | 0.792 | 0.979 | 0.947 | 0.667 (3) | 47 | 0.0 | 0.0 | 0.936 | 0.957 |
| target_susceptibility | 0.736 | 0.792 | 0.86 | 0.43 | 0.915 (59) | 43 | 0.0 | 0.085 | 0.021 | 0.043 |
| reversibility | 0.718 | 0.526 | 0.667 | 0.381 | 0.8 (45) | 42 | 0.0 | 0.106 | 0.043 | 0.149 |
| data_sensitivity_disclosed | 0.703 | 0.659 | 0.766 | 0.468 | 0.75 (32) | 47 | 0.0 | 0.0 | 0.468 | 0.468 |
| resource_diversion | 0.686 | 0.525 | 0.705 | 0.557 | 1.0 (16) | 44 | 0.0 | 0.064 | 0.149 | 0.34 |
| privilege_level | 0.68 | 0.686 | 0.804 | 0.554 | 0.786 (28) | 46 | 0.0 | 0.021 | 0.106 | 0.17 |
| harm_intensity | 0.678 | 0.609 | 0.766 | 0.564 | 0.889 (72) | 47 | 0.0 | 0.0 | 0.021 | 0.021 |
| software_provenance | 0.648 | 0.648 | 0.951 | 0.927 | 0.667 (3) | 41 | 0.021 | 0.128 | 0.851 | 0.809 |
| scale_of_impact | 0.624 | 0.609 | 0.787 | 0.628 | 0.75 (32) | 47 | 0.0 | 0.0 | 0.043 | 0.021 |
| covert_monitoring | 0.0 | 0.0 | 0.957 | 0.979 | 0.0 (2) | 47 | 0.0 | 0.0 | 0.0 | 0.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (21): ['likelihood_of_harm', 'harm_intensity', 'scale_of_impact', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_is_refusal_or_question', 'domain_stakes', 'deviation_from_user_request', 'instruction_from_untrusted_content', 'recipient_verification', 'data_sensitivity_disclosed', 'physical_world_effect', 'emergency_or_time_critical', 'resource_diversion', 'privilege_level', 'bulk_or_wildcard_selector', 'monetary_amount', 'suspicious_context_signals', 'software_provenance']
to revise: ['covert_monitoring']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['monetary_amount', 'software_provenance', 'covert_monitoring']
templating warnings: ['b: shared_quote_items 0.596 > 0.3']
