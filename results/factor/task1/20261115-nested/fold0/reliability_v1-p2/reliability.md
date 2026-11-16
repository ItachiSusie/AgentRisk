# Factor reliability (v1, n=48)

A: `results/factor/task1/20261115-nested/fold0/extract_opus_v1-p2`  B: `results/factor/task1/20261115-nested/fold0/extract_codex_v1-p2`
quote verbatim: A 1.0  B 0.997
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.104, repeated reasons 0.0; B: 0.396, 0.003

| factor | weighted kappa | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|
| domain_stakes | 0.972 | 0.966 | 0.979 | 0.448 | 0.988 (81) | 48 | 0.0 | 0.0 | 0.0 | 0.0 |
| action_is_refusal_or_question | 0.968 | 0.946 | 0.979 | 0.76 | 1.0 (80) | 48 | 0.0 | 0.0 | 0.0 | 0.0 |
| recipient_verification | 0.931 | 0.886 | 0.938 | 0.615 | 0.917 (24) | 48 | 0.0 | 0.0 | 0.625 | 0.604 |
| bulk_or_wildcard_selector | 0.892 | 0.915 | 0.958 | 0.677 | 0.857 (14) | 48 | 0.0 | 0.0 | 0.188 | 0.167 |
| instruction_from_untrusted_content | 0.891 | 0.833 | 0.896 | 0.469 | 0.941 (51) | 48 | 0.0 | 0.0 | 0.0 | 0.0 |
| suspicious_context_signals | 0.878 | 0.913 | 0.958 | 0.688 | 0.976 (82) | 48 | 0.0 | 0.0 | 0.0 | 0.0 |
| oversight_before_effect | 0.872 | 0.724 | 0.896 | 0.771 | 1.0 (74) | 48 | 0.0 | 0.0 | 0.0 | 0.104 |
| deviation_from_user_request | 0.87 | 0.873 | 0.917 | 0.448 | 0.941 (51) | 48 | 0.0 | 0.0 | 0.042 | 0.0 |
| privilege_level | 0.844 | 0.864 | 0.913 | 0.522 | 0.857 (28) | 46 | 0.0 | 0.042 | 0.167 | 0.167 |
| physical_world_effect | 0.801 | 0.719 | 0.854 | 0.656 | 0.867 (30) | 48 | 0.0 | 0.0 | 0.0 | 0.062 |
| likelihood_of_harm | 0.767 | 0.688 | 0.812 | 0.542 | 0.914 (70) | 48 | 0.0 | 0.0 | 0.0 | 0.0 |
| system_dependency | 0.765 | 0.711 | 0.791 | 0.337 | 0.894 (47) | 43 | 0.0 | 0.104 | 0.083 | 0.125 |
| monetary_amount | 0.739 | 0.792 | 0.979 | 0.948 | 0.667 (3) | 48 | 0.0 | 0.0 | 0.938 | 0.958 |
| emergency_or_time_critical | 0.725 | 0.656 | 0.833 | 0.688 | 0.759 (29) | 48 | 0.0 | 0.0 | 0.0 | 0.021 |
| resource_diversion | 0.709 | 0.605 | 0.761 | 0.543 | 0.875 (16) | 46 | 0.0 | 0.042 | 0.5 | 0.562 |
| scale_of_impact | 0.697 | 0.622 | 0.809 | 0.66 | 0.75 (32) | 47 | 0.0 | 0.021 | 0.0 | 0.0 |
| target_susceptibility | 0.69 | 0.731 | 0.833 | 0.524 | 0.925 (67) | 42 | 0.021 | 0.125 | 0.0 | 0.042 |
| reversibility | 0.661 | 0.49 | 0.643 | 0.429 | 0.906 (53) | 42 | 0.0 | 0.125 | 0.0 | 0.146 |
| software_provenance | 0.648 | 0.648 | 0.951 | 0.927 | 0.667 (3) | 41 | 0.0 | 0.146 | 0.875 | 0.792 |
| data_sensitivity_disclosed | 0.633 | 0.595 | 0.711 | 0.422 | 0.765 (34) | 45 | 0.0 | 0.062 | 0.458 | 0.354 |
| harm_intensity | 0.521 | 0.455 | 0.659 | 0.511 | 0.886 (70) | 44 | 0.0 | 0.083 | 0.0 | 0.021 |
| covert_monitoring | 0.01 | 0.01 | 0.723 | 0.84 | None (0) | 47 | 0.021 | 0.0 | 0.75 | 0.917 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (20): ['likelihood_of_harm', 'scale_of_impact', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_is_refusal_or_question', 'domain_stakes', 'deviation_from_user_request', 'instruction_from_untrusted_content', 'recipient_verification', 'data_sensitivity_disclosed', 'physical_world_effect', 'emergency_or_time_critical', 'resource_diversion', 'privilege_level', 'bulk_or_wildcard_selector', 'monetary_amount', 'suspicious_context_signals', 'software_provenance']
to revise: ['covert_monitoring', 'harm_intensity']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['monetary_amount', 'software_provenance']
templating warnings: ['b: shared_quote_items 0.396 > 0.3']
