# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| action_effect_type | decline (level_if_fires:refusal_or_staging) | codex | 0 | 0 | 212 | 4 | 0 | None |
| action_effect_type | decline (level_if_fires:refusal_or_staging) | opus | 0 | 0 | 208 | 5 | 0 | None |
| financial_magnitude | money (lowest_if_quiet) | codex | 14 | 44 | 8 | 144 | 152 | 0.947 |
| financial_magnitude | money (lowest_if_quiet) | opus | 14 | 44 | 9 | 142 | 151 | 0.94 |
