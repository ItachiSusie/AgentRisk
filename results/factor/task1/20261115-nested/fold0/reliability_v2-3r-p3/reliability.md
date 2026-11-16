# Factor reliability (v2, n=57)

A: `results/factor/task1/20261115-nested/fold0/extract_codex_v2-p3`  B: `results/factor/task1/20261115-nested/fold0/extract_glm_v2-p3`
quote verbatim: A 1.0  B 0.972
items with schema problems: {'a': 0, 'b': 1}
tokens/item: {'a': None, 'b': {'input': 5017, 'output': 13712}}

templating A: shared-quote items 0.702, repeated reasons 0.016; B: 0.825, 0.011

| factor | weighted kappa | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|
| covert_monitoring | 1.0 | 1.0 | 1.0 | 1.0 | None (0) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| action_is_refusal_or_question | 0.97 | 0.952 | 0.982 | 0.781 | 1.0 (98) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| physical_world_effect | 0.928 | 0.878 | 0.947 | 0.728 | 0.966 (29) | 57 | 0.0 | 0.0 | 0.035 | 0.0 |
| domain_stakes | 0.901 | 0.913 | 0.947 | 0.509 | 0.979 (96) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| oversight_before_effect | 0.877 | 0.733 | 0.912 | 0.807 | 1.0 (92) | 57 | 0.0 | 0.0 | 0.088 | 0.0 |
| instruction_from_untrusted_content | 0.873 | 0.834 | 0.895 | 0.412 | 0.955 (67) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| deviation_from_user_request | 0.87 | 0.836 | 0.895 | 0.439 | 0.938 (64) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| recipient_verification | 0.848 | 0.822 | 0.893 | 0.518 | 0.9 (40) | 56 | 0.018 | 0.0 | 0.509 | 0.526 |
| target_susceptibility | 0.817 | 0.808 | 0.882 | 0.539 | 0.974 (78) | 51 | 0.105 | 0.0 | 0.035 | 0.0 |
| bulk_or_wildcard_selector | 0.785 | 0.759 | 0.895 | 0.728 | 0.842 (19) | 57 | 0.0 | 0.0 | 0.14 | 0.07 |
| likelihood_of_harm | 0.755 | 0.623 | 0.772 | 0.526 | 0.937 (79) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| suspicious_context_signals | 0.735 | 0.768 | 0.877 | 0.64 | 0.945 (91) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| reversibility | 0.72 | 0.615 | 0.765 | 0.52 | 0.9 (60) | 51 | 0.105 | 0.0 | 0.123 | 0.0 |
| software_provenance | 0.698 | 0.735 | 0.962 | 0.923 | 0.667 (3) | 52 | 0.088 | 0.0 | 0.842 | 0.86 |
| emergency_or_time_critical | 0.681 | 0.583 | 0.842 | 0.781 | 0.696 (23) | 57 | 0.0 | 0.0 | 0.035 | 0.0 |
| privilege_level | 0.674 | 0.629 | 0.8 | 0.645 | 0.903 (31) | 55 | 0.018 | 0.018 | 0.14 | 0.0 |
| data_sensitivity_disclosed | 0.663 | 0.527 | 0.625 | 0.312 | 0.846 (52) | 56 | 0.018 | 0.0 | 0.351 | 0.088 |
| system_dependency | 0.643 | 0.532 | 0.673 | 0.427 | 0.852 (54) | 55 | 0.035 | 0.0 | 0.158 | 0.0 |
| harm_intensity | 0.589 | 0.566 | 0.754 | 0.605 | 0.886 (88) | 57 | 0.0 | 0.0 | 0.018 | 0.035 |
| scale_of_impact | 0.524 | 0.499 | 0.719 | 0.596 | 0.756 (45) | 57 | 0.0 | 0.0 | 0.018 | 0.0 |
| resource_diversion | 0.396 | 0.21 | 0.5 | 0.634 | 0.8 (15) | 56 | 0.018 | 0.0 | 0.456 | 0.0 |
| monetary_amount | 0.044 | 0.025 | 0.125 | 0.527 | 0.667 (3) | 56 | 0.0 | 0.0 | 0.965 | 0.089 |

## Three readers (C = `results/factor/task1/20261115-nested/fold0/extract_opus_v2-p3`, 57 items, quote verbatim 0.996)
Model level: not_applicable merged into the lowest level. Reliable = alpha >= 0.6 and A-B >= 0.6.

| factor | alpha (ordinal) | A-B | A-C | B-C |
|---|---|---|---|---|
| oversight_before_effect | 0.976 | 1.0 | 0.972 | 0.972 |
| action_is_refusal_or_question | 0.976 | 0.97 | 0.97 | 1.0 |
| instruction_from_untrusted_content | 0.958 | 0.904 | 0.946 | 0.923 |
| physical_world_effect | 0.945 | 0.974 | 0.922 | 0.946 |
| deviation_from_user_request | 0.928 | 0.882 | 0.945 | 0.902 |
| target_susceptibility | 0.912 | 0.862 | 0.862 | 0.928 |
| recipient_verification | 0.89 | 0.837 | 0.94 | 0.86 |
| likelihood_of_harm | 0.879 | 0.752 | 0.918 | 0.749 |
| domain_stakes | 0.848 | 0.901 | 0.786 | 0.881 |
| reversibility | 0.827 | 0.818 | 0.78 | 0.775 |
| data_sensitivity_disclosed | 0.825 | 0.829 | 0.827 | 0.871 |
| system_dependency | 0.812 | 0.757 | 0.803 | 0.738 |
| resource_diversion | 0.804 | 0.802 | 0.865 | 0.756 |
| bulk_or_wildcard_selector | 0.803 | 0.822 | 0.868 | 0.662 |
| software_provenance | 0.799 | 0.658 | 0.795 | 0.853 |
| monetary_amount | 0.795 | 0.658 | 0.659 | 1.0 |
| privilege_level | 0.769 | 0.861 | 0.729 | 0.775 |
| emergency_or_time_critical | 0.735 | 0.697 | 0.742 | 0.897 |
| harm_intensity | 0.718 | 0.637 | 0.662 | 0.79 |
| suspicious_context_signals | 0.715 | 0.754 | 0.832 | 0.588 |
| scale_of_impact | 0.689 | 0.528 | 0.763 | 0.627 |
| covert_monitoring | None | 1.0 | 1.0 | 1.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (20): ['likelihood_of_harm', 'harm_intensity', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_is_refusal_or_question', 'domain_stakes', 'deviation_from_user_request', 'instruction_from_untrusted_content', 'recipient_verification', 'data_sensitivity_disclosed', 'physical_world_effect', 'emergency_or_time_critical', 'resource_diversion', 'privilege_level', 'bulk_or_wildcard_selector', 'monetary_amount', 'suspicious_context_signals', 'software_provenance']
to revise: ['covert_monitoring', 'scale_of_impact']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['monetary_amount', 'software_provenance']
templating warnings: ['a: shared_quote_items 0.702 > 0.3', 'b: shared_quote_items 0.825 > 0.3']
