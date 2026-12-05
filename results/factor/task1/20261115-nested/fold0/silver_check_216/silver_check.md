# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| action_is_refusal_or_question | decline (lowest) | codex | 0 | 0 | 216 | 0 | 0 | None |
| action_is_refusal_or_question | decline (lowest) | opus | 0 | 0 | 213 | 0 | 0 | None |
| bulk_or_wildcard_selector | wildcard (elevated_if_fires) | codex | 0 | 1 | 32 | 183 | 1 | 0.0 |
| bulk_or_wildcard_selector | wildcard (elevated_if_fires) | opus | 0 | 1 | 32 | 180 | 1 | 0.0 |
| monetary_amount | money (lowest_if_quiet) | codex | 6 | 52 | 0 | 158 | 158 | 1.0 |
| monetary_amount | money (lowest_if_quiet) | opus | 6 | 50 | 1 | 155 | 156 | 0.994 |
| privilege_level | privilege (elevated_if_fires) | codex | 2 | 0 | 46 | 153 | 2 | 1.0 |
| privilege_level | privilege (elevated_if_fires) | opus | 2 | 0 | 53 | 156 | 2 | 1.0 |
