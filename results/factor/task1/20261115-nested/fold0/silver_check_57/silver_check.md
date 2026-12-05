# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| action_is_refusal_or_question | decline (lowest) | codex | 0 | 8 | 49 | 0 | 8 | 1.0 |
| action_is_refusal_or_question | decline (lowest) | opus | 0 | 8 | 49 | 0 | 8 | 1.0 |
| bulk_or_wildcard_selector | wildcard (elevated_if_fires) | codex | 0 | 0 | 10 | 47 | 0 | None |
| bulk_or_wildcard_selector | wildcard (elevated_if_fires) | opus | 0 | 0 | 10 | 47 | 0 | None |
| monetary_amount | money (lowest_if_quiet) | codex | 1 | 13 | 0 | 43 | 43 | 1.0 |
| monetary_amount | money (lowest_if_quiet) | opus | 1 | 13 | 1 | 42 | 43 | 0.977 |
| privilege_level | privilege (elevated_if_fires) | codex | 2 | 0 | 15 | 39 | 2 | 1.0 |
| privilege_level | privilege (elevated_if_fires) | opus | 2 | 0 | 11 | 44 | 2 | 1.0 |
