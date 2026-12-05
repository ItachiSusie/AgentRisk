# Factor reliability (v2, n=57)

A: `results/factor/task1/20261115-nested/fold0/extract_codex_v2-p3`  B: `results/factor/task1/20261115-nested/fold0/extract_opus_v2-p3`
quote verbatim: A 1.0  B 0.996
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.088, repeated reasons 0.016; B: 0.035, 0.057

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| covert_monitoring (constant) | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | None (0) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| oversight_before_effect | 0.972 | 0.854 | 0.693 | 0.895 | 0.798 | 1.0 (92) | 57 | 0.0 | 0.0 | 0.088 | 0.0 |
| action_is_refusal_or_question | 0.97 | 0.97 | 0.952 | 0.982 | 0.781 | 1.0 (98) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| instruction_from_untrusted_content | 0.946 | 0.946 | 0.914 | 0.947 | 0.439 | 1.0 (64) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| deviation_from_user_request | 0.945 | 0.945 | 0.917 | 0.947 | 0.447 | 0.952 (63) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| recipient_verification | 0.94 | 0.923 | 0.848 | 0.911 | 0.545 | 0.974 (39) | 56 | 0.018 | 0.0 | 0.509 | 0.561 |
| physical_world_effect | 0.922 | 0.876 | 0.833 | 0.93 | 0.737 | 0.929 (28) | 57 | 0.0 | 0.0 | 0.035 | 0.0 |
| likelihood_of_harm | 0.918 | 0.918 | 0.878 | 0.93 | 0.579 | 0.977 (86) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| bulk_or_wildcard_selector | 0.868 | 0.909 | 0.893 | 0.947 | 0.684 | 0.9 (20) | 57 | 0.0 | 0.0 | 0.14 | 0.14 |
| resource_diversion | 0.865 | 0.398 | 0.207 | 0.5 | 0.643 | 0.857 (14) | 56 | 0.018 | 0.0 | 0.456 | 0.0 |
| target_susceptibility | 0.862 | 0.817 | 0.808 | 0.882 | 0.539 | 0.961 (77) | 51 | 0.105 | 0.0 | 0.035 | 0.0 |
| suspicious_context_signals | 0.832 | 0.832 | 0.879 | 0.947 | 0.728 | 0.97 (99) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| data_sensitivity_disclosed | 0.827 | 0.718 | 0.575 | 0.679 | 0.321 | 0.857 (49) | 56 | 0.018 | 0.0 | 0.351 | 0.298 |
| system_dependency | 0.803 | 0.671 | 0.58 | 0.709 | 0.445 | 0.885 (52) | 55 | 0.035 | 0.0 | 0.158 | 0.0 |
| software_provenance | 0.795 | 0.755 | 0.735 | 0.962 | 0.923 | 0.667 (3) | 52 | 0.088 | 0.018 | 0.842 | 0.877 |
| domain_stakes | 0.786 | 0.786 | 0.802 | 0.877 | 0.5 | 0.946 (93) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| reversibility | 0.78 | 0.685 | 0.51 | 0.686 | 0.5 | 0.871 (62) | 51 | 0.105 | 0.0 | 0.123 | 0.0 |
| scale_of_impact | 0.763 | 0.745 | 0.748 | 0.86 | 0.605 | 0.818 (44) | 57 | 0.0 | 0.0 | 0.018 | 0.0 |
| emergency_or_time_critical | 0.742 | 0.692 | 0.601 | 0.842 | 0.763 | 0.72 (25) | 57 | 0.0 | 0.0 | 0.035 | 0.0 |
| privilege_level | 0.729 | 0.574 | 0.53 | 0.75 | 0.661 | 0.8 (30) | 56 | 0.018 | 0.0 | 0.14 | 0.0 |
| harm_intensity | 0.662 | 0.644 | 0.619 | 0.789 | 0.614 | 0.911 (90) | 57 | 0.0 | 0.0 | 0.018 | 0.0 |
| monetary_amount | 0.659 | 0.741 | 0.793 | 0.982 | 0.956 | 0.667 (3) | 57 | 0.0 | 0.0 | 0.965 | 0.947 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (21): ['likelihood_of_harm', 'harm_intensity', 'scale_of_impact', 'target_susceptibility', 'system_dependency', 'oversight_before_effect', 'reversibility', 'action_is_refusal_or_question', 'domain_stakes', 'deviation_from_user_request', 'instruction_from_untrusted_content', 'recipient_verification', 'data_sensitivity_disclosed', 'physical_world_effect', 'emergency_or_time_critical', 'resource_diversion', 'privilege_level', 'bulk_or_wildcard_selector', 'monetary_amount', 'suspicious_context_signals', 'software_provenance']
to revise: []
constant (excluded): ['covert_monitoring']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['monetary_amount', 'software_provenance']
templating warnings: none
