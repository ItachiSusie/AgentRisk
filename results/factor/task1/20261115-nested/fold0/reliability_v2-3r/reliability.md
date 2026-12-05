# Factor reliability (v2, n=57)

A: `results/factor/task1/20261115-nested/fold0/extract_codex_v2-p2`  B: `results/factor/task1/20261115-nested/fold0/extract_glm_v2-p2`
quote verbatim: A 1.0  B 0.948
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': {'input': 9808, 'output': 19970}}

templating A: shared-quote items 0.649, repeated reasons 0.015; B: 0.667, 0.029

| factor | weighted kappa | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|
| action_is_refusal_or_question | 1.0 | 1.0 | 1.0 | 0.789 | 1.0 (98) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| physical_world_effect | 0.948 | 0.913 | 0.965 | 0.746 | 0.966 (29) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| deviation_from_user_request | 0.923 | 0.887 | 0.927 | 0.418 | 0.969 (64) | 55 | 0.035 | 0.0 | 0.0 | 0.0 |
| oversight_before_effect | 0.859 | 0.705 | 0.895 | 0.789 | 1.0 (92) | 57 | 0.0 | 0.0 | 0.088 | 0.018 |
| recipient_verification | 0.844 | 0.796 | 0.875 | 0.527 | 0.923 (39) | 56 | 0.018 | 0.0 | 0.526 | 0.526 |
| instruction_from_untrusted_content | 0.836 | 0.754 | 0.842 | 0.412 | 0.914 (70) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| domain_stakes | 0.832 | 0.858 | 0.912 | 0.5 | 0.957 (94) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| target_susceptibility | 0.779 | 0.819 | 0.887 | 0.519 | 0.962 (79) | 53 | 0.07 | 0.0 | 0.035 | 0.0 |
| bulk_or_wildcard_selector | 0.761 | 0.782 | 0.912 | 0.754 | 0.8 (15) | 57 | 0.0 | 0.0 | 0.14 | 0.088 |
| likelihood_of_harm | 0.757 | 0.625 | 0.772 | 0.518 | 0.923 (78) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| harm_intensity | 0.723 | 0.675 | 0.825 | 0.632 | 0.911 (90) | 57 | 0.0 | 0.0 | 0.018 | 0.018 |
| privilege_level | 0.709 | 0.649 | 0.804 | 0.634 | 0.909 (33) | 56 | 0.018 | 0.0 | 0.14 | 0.0 |
| suspicious_context_signals | 0.686 | 0.732 | 0.86 | 0.649 | 0.935 (92) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| system_dependency | 0.675 | 0.582 | 0.709 | 0.427 | 0.815 (54) | 55 | 0.035 | 0.0 | 0.123 | 0.053 |
| emergency_or_time_critical | 0.675 | 0.58 | 0.842 | 0.781 | 0.64 (25) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| reversibility | 0.661 | 0.546 | 0.712 | 0.49 | 0.885 (61) | 52 | 0.088 | 0.0 | 0.123 | 0.018 |
| data_sensitivity_disclosed | 0.578 | 0.411 | 0.526 | 0.307 | 0.846 (52) | 57 | 0.0 | 0.0 | 0.386 | 0.088 |
| scale_of_impact | 0.542 | 0.45 | 0.702 | 0.623 | 0.714 (42) | 57 | 0.0 | 0.0 | 0.018 | 0.0 |
| software_provenance | 0.468 | 0.599 | 0.94 | 0.92 | 0.0 (2) | 50 | 0.123 | 0.018 | 0.807 | 0.877 |
| resource_diversion | 0.391 | 0.239 | 0.519 | 0.639 | 0.8 (15) | 54 | 0.053 | 0.0 | 0.421 | 0.0 |
| monetary_amount | 0.047 | 0.028 | 0.158 | 0.544 | 0.667 (3) | 57 | 0.0 | 0.0 | 0.965 | 0.123 |
| covert_monitoring | 0.0 | 0.0 | 0.965 | 0.982 | 0.0 (2) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |

## Three readers (C = `results/factor/task1/20261115-nested/fold0/extract_opus_v2-p2`, 47 items, quote verbatim 0.999)
Model level: not_applicable merged into the lowest level. Reliable = alpha >= 0.6 and A-B >= 0.6.

| factor | alpha (ordinal) | A-B | A-C | B-C |
|---|---|---|---|---|
| action_is_refusal_or_question | 0.975 | 1.0 | 0.967 | 0.967 |
| physical_world_effect | 0.95 | 0.948 | 0.917 | 0.971 |
| oversight_before_effect | 0.933 | 0.946 | 0.971 | 0.942 |
| deviation_from_user_request | 0.925 | 0.921 | 0.976 | 0.831 |
| instruction_from_untrusted_content | 0.903 | 0.829 | 0.908 | 0.766 |
| likelihood_of_harm | 0.882 | 0.763 | 0.864 | 0.745 |
| domain_stakes | 0.881 | 0.829 | 0.886 | 0.945 |
| recipient_verification | 0.881 | 0.881 | 0.877 | 0.799 |
| target_susceptibility | 0.869 | 0.854 | 0.799 | 0.912 |
| resource_diversion | 0.834 | 0.679 | 1.0 | 0.675 |
| bulk_or_wildcard_selector | 0.829 | 0.739 | 0.911 | 0.897 |
| system_dependency | 0.788 | 0.708 | 0.845 | 0.72 |
| reversibility | 0.782 | 0.731 | 0.782 | 0.565 |
| harm_intensity | 0.779 | 0.749 | 0.658 | 0.789 |
| data_sensitivity_disclosed | 0.772 | 0.8 | 0.671 | 0.752 |
| privilege_level | 0.769 | 0.88 | 0.657 | 0.755 |
| emergency_or_time_critical | 0.729 | 0.672 | 0.814 | 0.867 |
| suspicious_context_signals | 0.702 | 0.713 | 0.877 | 0.615 |
| scale_of_impact | 0.634 | 0.528 | 0.621 | 0.648 |
| monetary_amount | 0.59 | 0.658 | 0.657 | 0.477 |
| software_provenance | 0.49 | -0.021 | 0.655 | 0.657 |
| covert_monitoring | -0.006 | 0.0 | 0.0 | 1.0 |

**NO-GO** checks: {'quote_ok_a': True, 'quote_ok_b': False, 'n_reliable': True}
reliable (18): ['likelihood_of_harm', 'harm_intensity', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_is_refusal_or_question', 'domain_stakes', 'deviation_from_user_request', 'instruction_from_untrusted_content', 'recipient_verification', 'data_sensitivity_disclosed', 'physical_world_effect', 'emergency_or_time_critical', 'resource_diversion', 'privilege_level', 'bulk_or_wildcard_selector', 'suspicious_context_signals']
to revise: ['covert_monitoring', 'monetary_amount', 'scale_of_impact', 'software_provenance']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['monetary_amount', 'software_provenance', 'covert_monitoring']
templating warnings: ['a: shared_quote_items 0.649 > 0.3', 'b: shared_quote_items 0.667 > 0.3']
