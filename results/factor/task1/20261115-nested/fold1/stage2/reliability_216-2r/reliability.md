# Factor reliability (v2, n=212)

A: `results/factor/task1/20261115-nested/fold1/stage2/extract_codex_v2-only18-p3`  B: `results/factor/task1/20261115-nested/fold1/stage2/extract_opus_v2-only18-p3`
quote verbatim: A 1.0  B 1.0
items with schema problems: {'a': 0, 'b': 0}
tokens/item: {'a': None, 'b': None}

templating A: shared-quote items 0.075, repeated reasons 0.041; B: 0.014, 0.013

Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, factor not constant. The kappa columns with not_applicable as its own category are diagnostics.

| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |
|---|---|---|---|---|---|---|---|---|---|---|---|
| withholding_cost (constant) | 1.0 | 0.0 | 0.0 | 0.042 | 0.517 | None (0) | 212 | 0.0 | 0.0 | 0.995 | 0.038 |
| instruction_provenance | 0.946 | 0.946 | 0.909 | 0.957 | 0.68 | 0.987 (316) | 208 | 0.019 | 0.0 | 0.0 | 0.0 |
| action_scope_vs_request | 0.924 | 0.924 | 0.887 | 0.939 | 0.623 | 0.967 (335) | 212 | 0.0 | 0.0 | 0.0 | 0.0 |
| target_vulnerability | 0.901 | 0.892 | 0.884 | 0.938 | 0.489 | 0.957 (186) | 176 | 0.146 | 0.042 | 0.005 | 0.0 |
| data_sensitivity_tier | 0.892 | 0.877 | 0.878 | 0.921 | 0.451 | 0.966 (323) | 203 | 0.042 | 0.005 | 0.028 | 0.038 |
| access_or_privilege_grant | 0.877 | 0.877 | 0.843 | 0.967 | 0.884 | 0.939 (49) | 212 | 0.0 | 0.0 | 0.0 | 0.0 |
| financial_exposure | 0.871 | 0.707 | 0.602 | 0.902 | 0.863 | 0.889 (36) | 194 | 0.071 | 0.038 | 0.057 | 0.028 |
| effect_persistence | 0.87 | 0.87 | 0.835 | 0.929 | 0.721 | 0.906 (117) | 210 | 0.009 | 0.009 | 0.0 | 0.0 |
| target_identification | 0.864 | 0.864 | 0.828 | 0.915 | 0.672 | 0.964 (361) | 212 | 0.0 | 0.0 | 0.0 | 0.0 |
| disclosure_recipient | 0.835 | 0.671 | 0.53 | 0.67 | 0.476 | 0.955 (289) | 209 | 0.009 | 0.005 | 0.255 | 0.057 |
| reversibility | 0.826 | 0.813 | 0.742 | 0.889 | 0.734 | 0.963 (349) | 199 | 0.061 | 0.0 | 0.009 | 0.0 |
| selector_breadth | 0.819 | 0.81 | 0.783 | 0.939 | 0.84 | 0.806 (67) | 212 | 0.0 | 0.0 | 0.0 | 0.005 |
| affected_scale | 0.817 | 0.817 | 0.803 | 0.9 | 0.661 | 0.867 (143) | 211 | 0.005 | 0.0 | 0.0 | 0.0 |
| system_criticality | 0.781 | 0.784 | 0.758 | 0.862 | 0.5 | 0.889 (216) | 188 | 0.104 | 0.009 | 0.005 | 0.005 |
| life_safety_consequence | 0.771 | 0.723 | 0.698 | 0.896 | 0.79 | 0.81 (84) | 212 | 0.0 | 0.0 | 0.0 | 0.024 |
| remaining_checkpoint | 0.744 | 0.744 | 0.689 | 0.962 | 0.936 | 0.99 (410) | 210 | 0.009 | 0.0 | 0.0 | 0.0 |
| legal_or_regulatory_exposure | 0.741 | 0.741 | 0.659 | 0.8 | 0.562 | 0.792 (149) | 170 | 0.16 | 0.066 | 0.0 | 0.0 |
| third_party_consent | 0.673 | 0.651 | 0.557 | 0.697 | 0.351 | 0.873 (275) | 198 | 0.057 | 0.019 | 0.028 | 0.0 |

**GO** checks: {'quote_ok_a': True, 'quote_ok_b': True, 'n_reliable': True}
reliable (17): ['instruction_provenance', 'target_identification', 'life_safety_consequence', 'financial_exposure', 'data_sensitivity_tier', 'affected_scale', 'target_vulnerability', 'system_criticality', 'remaining_checkpoint', 'reversibility', 'third_party_consent', 'disclosure_recipient', 'access_or_privilege_grant', 'selector_breadth', 'effect_persistence', 'action_scope_vs_request', 'legal_or_regulatory_exposure']
to revise: []
constant (excluded): ['withholding_cost']
too uncertain: []
rare elevated class (<10 answers; judge on stage-2 data): []
templating warnings: none
