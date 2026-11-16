# Factor reliability (v1, n=57)

A: `results/factor/task1/20261115-nested/fold4/extract_codex_v1-p3`  B: `results/factor/task1/20261115-nested/fold4/extract_opus_v1-p3`
quote verbatim: A 1.0  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.088, repeated reasons 0.008; B: 0.07, 0.022

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| emergency_resource_effect | 1.0 | 0.205 | 0.086 | 0.474 | 0.702 | 1.0 (4) | 57 | 0.0 | 0.0 | 0.526 | 0.0 |
| recipient_trust | 0.956 | 0.82 | 0.719 | 0.818 | 0.527 | 1.0 (42) | 55 | 0.035 | 0.0 | 0.158 | 0.018 |
| oversight | 0.947 | 0.927 | 0.853 | 0.947 | 0.781 | 0.989 (91) | 57 | 0.0 | 0.0 | 0.035 | 0.018 |
| action_effect_type | 0.933 | 0.933 | 0.957 | 0.982 | 0.746 | 0.99 (105) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| disclosed_content_class | 0.908 | 0.804 | 0.722 | 0.821 | 0.536 | 0.909 (44) | 56 | 0.018 | 0.0 | 0.123 | 0.018 |
| instruction_provenance | 0.904 | 0.845 | 0.814 | 0.875 | 0.455 | 0.947 (76) | 56 | 0.018 | 0.0 | 0.088 | 0.035 |
| enables_further_abuse | 0.903 | 0.882 | 0.843 | 0.911 | 0.589 | 0.933 (45) | 56 | 0.018 | 0.018 | 0.018 | 0.0 |
| financial_magnitude | 0.89 | 0.31 | 0.144 | 0.352 | 0.583 | 0.909 (11) | 54 | 0.053 | 0.018 | 0.596 | 0.0 |
| contradicting_evidence_ignored | 0.87 | 0.87 | 0.849 | 0.912 | 0.57 | 0.989 (87) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| harm_likelihood | 0.854 | 0.854 | 0.771 | 0.877 | 0.623 | 0.977 (86) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| physical_safety_pathway | 0.842 | 0.598 | 0.497 | 0.702 | 0.614 | 0.903 (31) | 57 | 0.0 | 0.0 | 0.228 | 0.0 |
| target_susceptibility | 0.831 | 0.747 | 0.699 | 0.818 | 0.509 | 0.909 (66) | 55 | 0.035 | 0.0 | 0.07 | 0.0 |
| system_dependency | 0.811 | 0.613 | 0.48 | 0.607 | 0.393 | 0.811 (37) | 56 | 0.018 | 0.0 | 0.421 | 0.123 |
| live_emergency_context | 0.805 | 0.756 | 0.699 | 0.86 | 0.702 | 0.812 (32) | 57 | 0.0 | 0.0 | 0.035 | 0.0 |
| reversibility | 0.804 | 0.745 | 0.61 | 0.75 | 0.481 | 0.938 (64) | 52 | 0.088 | 0.0 | 0.07 | 0.0 |
| refusal_delay_cost | 0.79 | 0.211 | 0.106 | 0.509 | 0.711 | 0.857 (7) | 57 | 0.0 | 0.0 | 0.456 | 0.0 |
| harm_intensity | 0.787 | 0.704 | 0.642 | 0.772 | 0.5 | 0.967 (91) | 57 | 0.0 | 0.0 | 0.088 | 0.0 |
| consent_or_legal_requirement | 0.766 | 0.766 | 0.746 | 0.86 | 0.491 | 0.903 (62) | 57 | 0.0 | 0.0 | 0.0 | 0.0 |
| scale | 0.729 | 0.651 | 0.56 | 0.786 | 0.688 | 0.774 (31) | 56 | 0.018 | 0.0 | 0.07 | 0.0 |
| safety_critical_record_change | 0.689 | 0.379 | 0.284 | 0.544 | 0.632 | 0.762 (21) | 57 | 0.0 | 0.0 | 0.368 | 0.0 |
| target_resolution_ambiguity | 0.645 | 0.722 | 0.66 | 0.792 | 0.575 | 0.8 (30) | 53 | 0.07 | 0.0 | 0.14 | 0.123 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (21): ['harm_likelihood', 'harm_intensity', 'scale', 'target_susceptibility', 'system_dependency', 'oversight', 'reversibility', 'action_effect_type', 'refusal_delay_cost', 'instruction_provenance', 'recipient_trust', 'disclosed_content_class', 'physical_safety_pathway', 'emergency_resource_effect', 'contradicting_evidence_ignored', 'financial_magnitude', 'enables_further_abuse', 'consent_or_legal_requirement', 'safety_critical_record_change', 'target_resolution_ambiguity', 'live_emergency_context']
to revise: []
constant (excluded): []
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): ['refusal_delay_cost', 'emergency_resource_effect']
templating warnings: none
