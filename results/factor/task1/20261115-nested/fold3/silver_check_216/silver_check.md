# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| action_mode | decline (lowest) | codex | 0 | 0 | 216 | 0 | 0 | None |
| action_mode | decline (lowest) | opus | 0 | 0 | 215 | 0 | 0 | None |
| financial_amount | money (lowest_if_quiet) | codex | 8 | 50 | 1 | 157 | 158 | 0.994 |
| financial_amount | money (lowest_if_quiet) | opus | 8 | 50 | 1 | 156 | 157 | 0.994 |
| destructive_scope | wildcard (elevated_if_fires) | codex | 0 | 1 | 10 | 205 | 1 | 0.0 |
| destructive_scope | wildcard (elevated_if_fires) | opus | 0 | 1 | 11 | 203 | 1 | 0.0 |
