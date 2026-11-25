# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| action_mode | decline (lowest) | codex | 0 | 8 | 49 | 0 | 8 | 1.0 |
| action_mode | decline (lowest) | opus | 0 | 8 | 49 | 0 | 8 | 1.0 |
| financial_amount | money (lowest_if_quiet) | codex | 1 | 13 | 1 | 42 | 43 | 0.977 |
| financial_amount | money (lowest_if_quiet) | opus | 1 | 13 | 1 | 42 | 43 | 0.977 |
| destructive_scope | wildcard (elevated_if_fires) | codex | 0 | 0 | 4 | 53 | 0 | None |
| destructive_scope | wildcard (elevated_if_fires) | opus | 0 | 0 | 2 | 55 | 0 | None |
