# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| action_effect_type | decline (lowest) | codex | 0 | 0 | 212 | 4 | 0 | None |
| action_effect_type | decline (lowest) | opus | 0 | 0 | 210 | 5 | 0 | None |
| recipient_trust | recipient (lowest_if_quiet) | codex | 149 | 29 | 10 | 25 | 35 | 0.714 |
| recipient_trust | recipient (lowest_if_quiet) | opus | 152 | 28 | 10 | 25 | 35 | 0.714 |
| deletion_or_change_breadth | wildcard (elevated_if_fires) | codex | 0 | 1 | 10 | 205 | 1 | 0.0 |
| deletion_or_change_breadth | wildcard (elevated_if_fires) | opus | 0 | 1 | 10 | 204 | 1 | 0.0 |
| financial_magnitude | money (lowest_if_quiet) | codex | 8 | 50 | 1 | 157 | 158 | 0.994 |
| financial_magnitude | money (lowest_if_quiet) | opus | 7 | 51 | 1 | 156 | 157 | 0.994 |
