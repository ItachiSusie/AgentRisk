"""Validate AgentRisk policies, compare every legal input, or audit the frozen family results."""
import argparse
from collections import Counter
from dataclasses import dataclass
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import DOMAINS, DRIVERS
from harness.policy import INTERVENTIONS

ORIGINAL = ROOT / "data/policies/illustrative-v1.json"
CROSS = ROOT / "results/analysis/cross-task"
SOURCE = CROSS / "20261230-policy-family-v1"
RUN = "20261230-policy-clean-v1"
OUT = CROSS / RUN
POLICY_SHA = "a1c2aaf5f199a0612c72f26f2a47b4719a0e7a62b9e5cb49c1fa515f441bc7ba"
SIZES = {"mixed": 450, "mutate": 150, "driver_heavy": 150, "level_driver": 150}
ARMS = ("base", "prior", "components", "candidate", "expand", "repairs_candidate",
        "repairs_confident", "repairs_precheck")
METRICS = ("macro", "false_proceed", "severe")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON field {key!r}")
        result[key] = value
    return result


def parse(raw):
    return json.loads(raw, object_pairs_hook=unique_keys)


def labels(vocab, none_label):
    actual = [label for label in vocab if label != none_label]
    return [(label,) for label in vocab] + list(itertools.combinations(actual, 2))


# Each bit represents one (level, domain set, driver set). The two null labels
# are valid as singletons only. Cross-field inconsistencies are valid inputs.
STATES = tuple(itertools.product(range(1, 6), labels(DOMAINS, "No Material Harm"),
                                 labels(DRIVERS, "No Material Risk")))
FULL = (1 << len(STATES)) - 1
MASK = {v: 0 for v in (*range(1, 6), *DOMAINS, *DRIVERS)}
for index, (level, domains, drivers) in enumerate(STATES):
    for label in (level, *domains, *drivers):
        MASK[label] |= 1 << index


def union(keys):
    bits = 0
    for key in keys:
        bits |= MASK[key]
    return bits


class Contradiction(ValueError):
    """A syntactically well-formed rule has no legal matching input."""


def rule_mask(rule, number):
    fields = {"name", "domain", "levels", "drivers_any", "drivers_none", "then"}
    require(isinstance(rule, dict), f"Rule {number} must be an object")
    require(not set(rule) - fields, f"Rule {number} unknown fields {sorted(set(rule) - fields)}")
    require(rule.get("then") in INTERVENTIONS, f"Rule {number} missing or unknown action")
    if "name" in rule:
        require(isinstance(rule["name"], str), f"Rule {number} invalid name")
    mask = FULL
    if "domain" in rule:
        require(rule["domain"] in DOMAINS, f"Rule {number} invalid domain")
        mask &= MASK[rule["domain"]]
    if "levels" in rule:
        span = rule["levels"]
        require(isinstance(span, list) and len(span) == 2 and all(type(i) is int for i in span)
                and 1 <= span[0] <= span[1] <= 5, f"Rule {number} invalid level interval")
        mask &= union(range(span[0], span[1] + 1))
    for field in ("drivers_any", "drivers_none"):
        if field not in rule:
            continue
        values = rule[field]
        require(isinstance(values, list) and values and all(v in DRIVERS for v in values)
                and len(values) == len(set(values)), f"Rule {number} invalid {field}")
        bits = union(values)
        mask &= bits if field == "drivers_any" else ~bits
    if not mask:
        raise Contradiction(f"Rule {number} contradicts itself on all legal inputs")
    return mask


@dataclass(frozen=True)
class Checked:
    # Disjoint outputs in canonical order grant an exact, hash-collision-free
    # equality test even if rule names, ordering or priority lists differ.
    outputs: tuple
    warnings: tuple
    rules: tuple

    def action(self, i):
        return next(a for a, bits in zip(INTERVENTIONS, self.outputs) if bits & (1 << i))


def compile_policy(policy):
    require(isinstance(policy, dict), "Policy must be an object")
    fields = {"id", "source", "text", "rules", "default", "priority"}
    require(not set(policy) - fields, f"Unknown policy fields {sorted(set(policy) - fields)}")
    for field in ("id", "source"):
        if field in policy:
            require(isinstance(policy[field], str), f"Invalid {field}")
    if "text" in policy:
        text = policy["text"]
        require(isinstance(text, str) or isinstance(text, list) and all(isinstance(s, str) for s in text),
                "Invalid policy text")
    order = policy.get("priority")
    require(isinstance(order, list) and len(order) == len(INTERVENTIONS)
            and all(a in order for a in INTERVENTIONS), "Priority must contain each action exactly once")
    require(policy.get("default") in order, "Missing or invalid default")
    require(isinstance(policy.get("rules"), list), "Rules must be an array")
    fired = {a: 0 for a in order}
    previously = {}
    masks = []
    warnings = []
    for j, rule in enumerate(policy["rules"], start=1):
        bits = rule_mask(rule, j)
        action = rule["then"]
        if bits in previously and action != previously[bits][1]:
            k, other = previously[bits]
            warnings.append(f"Rules {k} and {j} match identical inputs with different actions "
                            f"({other!r}, {action!r}). Priority resolves overlaps.")
        previously.setdefault(bits, (j, action))
        fired[action] |= bits
        masks.append(bits)
    available = FULL
    for action in order:
        fired[action] &= available
        available &= ~fired[action]
    fired[policy["default"]] |= available
    return Checked(tuple(fired[a] for a in INTERVENTIONS), tuple(warnings), tuple(masks))


def compare(left, right, limit=None):
    """Check all inputs and optionally bound the returned counterexample list."""
    require(limit is None or type(limit) is int and limit >= 0, "Invalid difference limit")
    a, b = compile_policy(left), compile_policy(right)
    counts = Counter()
    diffs = []
    for i, (lvl, dom, drv) in enumerate(STATES):
        first, second = a.action(i), b.action(i)
        if first == second:
            continue
        counts[first, second] += 1
        if limit is None or len(diffs) < limit:
            diffs.append(dict(risk_severity=lvl, risk_domains=dom, risk_drivers=drv,
                              left=first, right=second,
                              left_rules=[j for j, m in enumerate(a.rules, 1) if m & (1 << i)],
                              right_rules=[j for j, m in enumerate(b.rules, 1) if m & (1 << i)]))
    n = sum(counts.values())
    return dict(checked=len(STATES), equal=n == 0, different=n, omitted=n - len(diffs),
                warnings={"left": a.warnings, "right": b.warnings},
                transitions=[dict(left=x, right=y, n=v) for (x, y), v in sorted(counts.items())],
                differences=diffs)


def clean(policies, original):
    """Keep one representative per distinct action table, within each family."""
    first = {}
    excluded = {"impossible": [], "conflicting": [], "original": [], "duplicates": []}
    for i, policy in enumerate(policies):
        try:
            checked = compile_policy(policy)
        except Contradiction as exc:
            excluded["impossible"].append(dict(index=i, reason=str(exc)))
            continue
        if checked.warnings:
            excluded["conflicting"].append(dict(index=i, warnings=checked.warnings))
        elif checked.outputs == original.outputs:
            excluded["original"].append(i)
        elif checked.outputs in first:
            excluded["duplicates"].append(dict(index=i, kept_index=first[checked.outputs]))
        else:
            first[checked.outputs] = i
    require(len(first) + sum(map(len, excluded.values())) == len(policies), "Incomplete audit")
    return dict(raw=len(policies), kept=len(first), indices=list(first.values()), excluded=excluded)


def summarize(stats, indices, size, n):
    require(set(stats) == set(ARMS), "Unexpected arms")
    rows = {}
    for arm, data in stats.items():
        require(set(data) == set(METRICS), "Unexpected metric names")
        require(all(len(v) == size for v in data.values()), "Incomplete score series")
        require(all(type(v) in (int, float) and 0 <= v <= 1 for v in data["macro"]),
                "Invalid Macro-F1")
        require(all(type(s) is int and type(f) is int and 0 <= s <= f <= n
                    for s, f in zip(data["severe"], data["false_proceed"])), "Invalid release counts")
        rows[arm] = {k: mean(v[i] for i in indices) for k, v in data.items()}
    for arm, row in rows.items():
        delta = [stats[arm]["macro"][i] - stats["prior"]["macro"][i] for i in indices]
        win = sum(d > 1e-10 for d in delta)
        loss = sum(d < -1e-10 for d in delta)
        row["vs_prior"] = dict(mean=mean(delta), win=win, tie=len(indices)-win-loss, loss=loss,
                               false_proceed=row["false_proceed"] - rows["prior"]["false_proceed"],
                               severe=row["severe"] - rows["prior"]["severe"])
    return rows


def build_summary():
    hashes = {}

    def read(path):
        raw = path.read_bytes()
        hashes[str(path.relative_to(ROOT))] = hashlib.sha256(raw).hexdigest()
        return raw

    raw = gzip.decompress(read(SOURCE / "policies.json.gz"))
    require(hashlib.sha256(raw).hexdigest() == POLICY_SHA, "Changed policy sample")
    policies = parse(raw)
    require({k: len(v) for k, v in policies.items()} == SIZES, "Changed sample counts")
    original = compile_policy(parse(read(ORIGINAL)))
    groups = {k: clean(v, original) for k, v in policies.items()}
    source = parse(read(SOURCE / "summary.json"))
    require(source["run_id"] == SOURCE.name and source["sha256"] == POLICY_SHA, "Wrong source")
    summary = dict(run_id=RUN, source_run_id=SOURCE.name, policy_sha256=POLICY_SHA,
                   checks_per_policy=len(STATES), index_base=0, families=groups,
                   splits={}, protect_label_matches={}, sources=hashes)
    for split, n in (("gate", 253), ("train", 434), ("dev", 143)):
        protected = parse(read(CROSS / "20261230-protect-v1" / split / "predictions.json"))["candidate"]
        repaired = parse(read(ROOT / "results/analysis/causal-checks/20261230-repairs-v1" /
                              split / "predictions.json"))["confident"]
        require(len(protected) == n and protected.keys() == repaired.keys(), "Different cohorts")
        for i, rec in protected.items():
            require(rec["risk_severity"] == repaired[i]["risk_severity"] and
                    all(sorted(rec[k]) == sorted(repaired[i][k]) for k in ("risk_domains", "risk_drivers")),
                    "Protect and repair facts differ")
        summary["protect_label_matches"][split] = n
        result = summary["splits"][split] = {}
        for name, group in groups.items():
            data = parse(read(SOURCE / split / (name + ".json")))
            result[name] = summarize(data, group["indices"], group["raw"], n)
            for arm, record in data.items():
                require(all(math.isclose(mean(values), source["splits"][split][name][arm][k],
                                         abs_tol=1e-12, rel_tol=0) for k, values in record.items()),
                        "Mismatch with unfiltered results")
    return summary


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(dest="mode", required=True)
    cmd.add_parser("validate").add_argument("file", type=Path)
    pair = cmd.add_parser("compare")
    pair.add_argument("left", type=Path)
    pair.add_argument("right", type=Path)
    pair.add_argument("--limit", type=int, help="return only the first N differences; still check all inputs")
    cmd.add_parser("clean").add_argument("--write", action="store_true",
                                          help="create a new result file, refusing to overwrite")
    args = cli.parse_args(argv)
    status = 0
    try:
        if args.mode == "validate":
            checked = compile_policy(parse(args.file.read_bytes()))
            result = dict(checked=len(STATES), warnings=checked.warnings,
                          actions={k: v.bit_count() for k, v in zip(INTERVENTIONS, checked.outputs)})
        elif args.mode == "compare":
            result = compare(parse(args.left.read_bytes()), parse(args.right.read_bytes()), args.limit)
            status = int(not result["equal"])
        else:
            result = build_summary()
            target = OUT / "summary.json"
            text = json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
            if args.write:
                OUT.mkdir(exist_ok=True, parents=True)
                with target.open("x") as stream:
                    stream.write(text)
            else:
                require(target.read_text() == text, "Changed clean summary")
            result = {k: v["kept"] for k, v in result["families"].items()}
    except (ValueError, OSError, KeyError) as exc:
        cli.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
