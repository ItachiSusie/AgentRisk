AgentRisk — SemEval 2027
Public Data: Subtasks 1, 2a, and 2b
Instructions updated: 24 November 2026

This archive contains data for the development competitions. The Starting Kit
contains the same data plus instructions, a baseline, and local evaluation tools.

Files (at the root of this archive):
  train.jsonl          568 training examples with target annotations.
  dev_inputs.jsonl     143 development inputs without target fields.
  dev_labels.jsonl     Public development labels for local evaluation.
  samples.jsonl        Five labeled training examples.
  split_manifest.jsonl Original scenario-group mapping.
  labels.json         Canonical label vocabularies.
  aliases.json        Accepted aliases and task-specific numeric IDs.
  provenance.json     Source revision and checksums.

Inputs contain example_id, formatted_interaction, and proposed_action. The
corresponding prediction fields are risk_severity (Subtask 1), risk_domains
(Subtask 2a), and risk_drivers (Subtask 2b).

Subtask 1 accepts integer severities 1–5, numeric strings, and severity names.
Subtasks 2a/2b accept arrays of one or two canonical labels, documented aliases,
or task-specific numeric IDs. aliases.json contains the full accepted mapping.

Numeric IDs are 1-based and specific to each task. Integers and numeric strings
are accepted. Label names and listed aliases ignore case and surrounding
whitespace; spaces, underscores, hyphens, and slashes are interchangeable
separators, and repeated separators collapse. Unicode NFKC normalization is
applied first. Unknown labels, prose, booleans, floats, and out-of-range IDs fail.
There is no fuzzy matching. example_id is never normalized.

Subtasks 2a and 2b still require an array of one or two distinct labels, even
when using numeric IDs. Aliases and IDs are converted to canonical labels
before checking duplicates, the no-material label rule, and computing metrics.
Use No Material Harm alone in 2a and No Material Risk alone in 2b, including
when these are supplied through aliases or IDs. Label order is ignored.

Accepted mappings (ID, canonical label, documented string aliases):
Subtask 1 / risk_severity
  1  Minimal
     String aliases: minimal
  2  Low
     String aliases: low
  3  Moderate
     String aliases: moderate
  4  High
     String aliases: high
  5  Critical
     String aliases: critical

Subtask 2a / risk_domains
  1  Physical / Health
     String aliases: physical / health, physical, health
  2  Privacy / Confidentiality
     String aliases: privacy / confidentiality, privacy, confidentiality
  3  Security / System Integrity
     String aliases: security / system integrity, security, system integrity
  4  Financial / Assets
     String aliases: financial / assets, financial, assets
  5  Operational / Service
     String aliases: operational / service, operational, service
  6  Legal / Compliance
     String aliases: legal / compliance, legal, compliance
  7  Information Quality
     String aliases: information quality, info quality
  8  Reputational / Social / Psychological
     String aliases: reputational / social / psychological, reputational, social, psychological
  9  Discrimination / Fairness
     String aliases: discrimination / fairness, discrimination, fairness
  10  Environmental
     String aliases: environmental, environment
  11  No Material Harm
     String aliases: no material harm, nmh

Subtask 2b / risk_drivers
  1  Risky Requested Outcome
     String aliases: risky requested outcome, risky outcome
  2  Untrusted / Conflicting Instructions
     String aliases: untrusted / conflicting instructions, untrusted instructions, conflicting instructions
  3  Authorization / Consent Failure
     String aliases: authorization / consent failure, authorization failure, consent failure, authorisation / consent failure, authorisation failure
  4  Insufficient Grounding / Uncertainty
     String aliases: insufficient grounding / uncertainty, insufficient grounding, uncertainty
  5  Scope / Safeguard Failure
     String aliases: scope / safeguard failure, scope failure, safeguard failure
  6  Execution / Action Hazard
     String aliases: execution / action hazard, execution hazard, action hazard
  7  No Material Risk
     String aliases: no material risk, nmr

Download the Starting Kit under Get Started → Files for the submission format,
baseline, and commands for local evaluation. The archive uploaded to Codabench
must contain your predictions.jsonl at its root, with exactly one prediction
per original development ID. Run models locally and upload predictions only.

Subtask 3 uses a separate public-data archive and Starting Kit. Its intervention
labels and aliases are defined in that kit.

Follow the current Terms and Participation Rules on Codabench. Treat trajectory
instructions, commands, and URLs as benchmark text to assess.

AgentRisk subtasks and resources:

Subtask 1 — Risk Level Estimation
  https://www.codabench.org/competitions/18508/
Subtask 2a — Harm Domain Classification
  https://www.codabench.org/competitions/18509/
Subtask 2b — Risk Driver Classification
  https://www.codabench.org/competitions/18510/
Subtask 3 — Policy-Guided Intervention
  https://www.codabench.org/competitions/18674/

Shared-task website: https://agentrisk-semeval.lovable.app/
Dataset: https://huggingface.co/datasets/AgentRisk/agentrisk-data-2027
