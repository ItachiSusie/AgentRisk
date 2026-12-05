# Silver check (rule cue vs reader, model level)

Agreement = share of the checked cells (which cells depends on the direction) where the reader's answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.

| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |
|---|---|---|---|---|---|---|---|---|
| disclosure_recipient | recipient (lowest_if_quiet) | codex | 146 | 34 | 5 | 29 | 34 | 0.853 |
| disclosure_recipient | recipient (lowest_if_quiet) | opus | 137 | 40 | 4 | 30 | 34 | 0.882 |
| selector_breadth | wildcard (elevated_if_fires) | codex | 0 | 1 | 30 | 185 | 1 | 0.0 |
| selector_breadth | wildcard (elevated_if_fires) | opus | 0 | 1 | 37 | 174 | 1 | 0.0 |
| financial_exposure | money (lowest_if_quiet) | codex | 10 | 46 | 6 | 139 | 145 | 0.959 |
| financial_exposure | money (lowest_if_quiet) | opus | 14 | 43 | 14 | 133 | 147 | 0.905 |
