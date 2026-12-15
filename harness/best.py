"""Which run of each subtask the Subtask 3 combination uses when you do not name one.

    python -m harness.best              # rebuild results/BEST.json from the dev runs on disk
    python -m harness.best --show       # print it without changing anything

results/BEST.json holds named combinations. Two come with the repository:

    dev       the best dev run of each subtask, by that subtask's own metric. This is the default
              of `python -m harness.task3_combine`. It is a selection over many candidates (on
              2026-12-16: 118 Subtask 1, 136 Subtask 2a and 124 Subtask 2b dev runs), so its score
              is an optimistic bound (the highest of many draws is high partly by luck), not an
              estimate of what the test set will give.
    traincv   the configuration chosen on train-CV, as README.md's harness table records it, scored
              on dev. This is the choice the repository's convention sanctions: dev is the held-out
              final test and tuning happens on train-CV (docs/next-round-plan.md:45). Pinned by hand.

Reporting both is free, since combining costs no tokens, and it keeps the gap between "the best we
could pick afterwards" and "what we actually chose beforehand" visible.

An entry with "pinned": true is never overwritten by a rebuild. A candidate must be a dev run of
results/<model>/task{1,2a,2b}/ with a metrics.json, every example answered and none failed; joint
(multi-task) runs are not scanned, but any run can still be named on the command line.
"""
import argparse
import datetime
import json

from .data import RESULTS, ROOT

BEST_FILE = RESULTS / "BEST.json"
TASKS = ("task1", "task2a", "task2b")
METRIC_KEY = {"task1": "task1_mae", "task2a": "task2a_mean_jaccard", "task2b": "task2b_mean_jaccard"}
LOWER_IS_BETTER = {"task1": True, "task2a": False, "task2b": False}
SKIP_MODELS = {"_smoke", "analysis", "combined", "factor", "medagentbench-pilot"}

# The train-CV choice, from README.md's "harness（train-CV 5 折）" table. Scored on dev by the runs below.
TRAINCV_CHOICE = {
    "task1": ("results/claude-opus-4-8/task1/zero-shot-rubric-v2-samples5/20261202-012600", 0.1772),
    "task2a": ("results/claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4-sevgate-either/20261202-231800", 0.9061),
    "task2b": ("results/claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v2/20261203-022300", 0.8348),
}


def _entry(run, task, traincv=None, pinned=False):
    metrics = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
    return {"run": str(run.resolve().relative_to(ROOT)), "model": run.parent.parent.parent.name,
            "experiment": run.parent.name, "run_id": run.name,
            "metric": METRIC_KEY[task], "dev": metrics[METRIC_KEY[task]], "traincv": traincv, "pinned": pinned}


def candidates(task):
    """Every finished dev run of one subtask, best first."""
    found = []
    for run in sorted(RESULTS.glob("*/{}/*/*/".format(task))):
        if run.parent.parent.parent.name in SKIP_MODELS or not (run / "metrics.json").exists():
            continue
        config = json.loads((run / "config.json").read_text(encoding="utf-8")) if (run / "config.json").exists() else {}
        if config.get("split") not in ("dev", None) or not str(config.get("data_file", "dev.jsonl")).endswith("dev.jsonl"):
            continue
        metrics = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
        if METRIC_KEY[task] not in metrics or metrics.get("n_failed") or not metrics.get("n_success"):
            continue
        found.append((metrics[METRIC_KEY[task]], metrics["n_success"], run))
    found.sort(key=lambda item: (item[0] if LOWER_IS_BETTER[task] else -item[0], str(item[2])))
    return found


def build():
    """Rewrite results/BEST.json, keeping every pinned entry as it is."""
    old = load() if BEST_FILE.exists() else {"combos": {}}
    combos = {
        "dev": {"description": "每个子任务 dev 上最好的运行（选择后的乐观上界，不是泛化估计）", },
        "traincv": {"description": "train-CV 选出的配置，在 dev 上的运行（仓库约定认可的那一组）"},
    }
    for task in TASKS:
        pinned = (old.get("combos", {}).get("dev", {}) or {}).get(task)
        if pinned and pinned.get("pinned"):
            combos["dev"][task] = pinned
        else:
            found = candidates(task)
            if not found:
                raise SystemExit("no finished dev run for " + task)
            combos["dev"][task] = _entry(found[0][2], task)
            combos["dev"][task]["candidates"] = len(found)
        path, traincv = TRAINCV_CHOICE[task]
        combos["traincv"][task] = _entry(ROOT / path, task, traincv=traincv, pinned=True)
    payload = {"updated": datetime.date.today().isoformat(),
               "note": "由 python -m harness.best 生成；pinned 的条目不会被覆盖。combo 的用途见该模块的说明。",
               "combos": combos}
    BEST_FILE.write_text(json.dumps(payload, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def load():
    if not BEST_FILE.exists():
        raise SystemExit("{} does not exist yet; run `python -m harness.best` first".format(
            BEST_FILE.relative_to(ROOT)))
    return json.loads(BEST_FILE.read_text(encoding="utf-8"))


def combo(name="dev"):
    """task -> run path, for one named combination."""
    combos = load()["combos"]
    if name not in combos:
        raise SystemExit("unknown combination {!r}; BEST.json has: {}".format(name, ", ".join(combos)))
    return {task: combos[name][task]["run"] for task in TASKS}


def show(payload):
    lines = ["results/BEST.json  (updated {})".format(payload["updated"])]
    for name, combo_data in payload["combos"].items():
        lines += ["", "{}: {}".format(name, combo_data.get("description", ""))]
        for task in TASKS:
            entry = combo_data[task]
            lines.append("  {:7s} {:.4f} ({})  {}/{}{}".format(
                task, entry["dev"], entry["metric"], entry["model"], entry["experiment"],
                "  [pinned]" if entry.get("pinned") else "  (best of {})".format(entry.get("candidates", "?"))))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--show", action="store_true", help="print the file without rebuilding it")
    args = parser.parse_args()
    print(show(load() if args.show else build()))


if __name__ == "__main__":
    main()
