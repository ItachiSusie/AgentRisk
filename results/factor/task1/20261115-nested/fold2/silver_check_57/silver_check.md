# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| action_effect_type | decline (lowest) | codex | 0 | 8 | 44 | 5 | 8 | 1.0 |
| action_effect_type | decline (lowest) | opus | 0 | 8 | 45 | 4 | 8 | 1.0 |
| recipient_trust | recipient (lowest_if_quiet) | codex | 23 | 17 | 3 | 14 | 17 | 0.824 |
| recipient_trust | recipient (lowest_if_quiet) | opus | 23 | 17 | 1 | 16 | 17 | 0.941 |
| deletion_or_change_breadth | wildcard (elevated_if_fires) | codex | 0 | 0 | 3 | 54 | 0 | None |
| deletion_or_change_breadth | wildcard (elevated_if_fires) | opus | 0 | 0 | 5 | 52 | 0 | None |
| financial_magnitude | money (lowest_if_quiet) | codex | 1 | 13 | 1 | 42 | 43 | 0.977 |
| financial_magnitude | money (lowest_if_quiet) | opus | 1 | 13 | 1 | 42 | 43 | 0.977 |
