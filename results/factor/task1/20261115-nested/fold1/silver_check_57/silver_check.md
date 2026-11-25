# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| disclosure_recipient | recipient (lowest_if_quiet) | codex | 23 | 17 | 2 | 15 | 17 | 0.882 |
| disclosure_recipient | recipient (lowest_if_quiet) | opus | 20 | 20 | 2 | 15 | 17 | 0.882 |
| selector_breadth | wildcard (elevated_if_fires) | codex | 0 | 0 | 8 | 49 | 0 | None |
| selector_breadth | wildcard (elevated_if_fires) | opus | 0 | 0 | 9 | 48 | 0 | None |
| financial_exposure | money (lowest_if_quiet) | codex | 2 | 12 | 3 | 40 | 43 | 0.93 |
| financial_exposure | money (lowest_if_quiet) | opus | 2 | 11 | 3 | 39 | 42 | 0.929 |
