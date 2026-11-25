# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| action_effect_type | decline (level_if_fires:refusal_or_staging) | codex | 8 | 0 | 45 | 4 | 8 | 1.0 |
| action_effect_type | decline (level_if_fires:refusal_or_staging) | opus | 8 | 0 | 44 | 5 | 8 | 1.0 |
| financial_magnitude | money (lowest_if_quiet) | codex | 2 | 11 | 4 | 37 | 41 | 0.902 |
| financial_magnitude | money (lowest_if_quiet) | opus | 2 | 11 | 4 | 39 | 43 | 0.907 |
