"""One-off import of the AgentRiskUpdate package into results/ (kept as the record of how these results got here).

    python src/import_agentriskupdate.py [--source /Users/CS/AgentRisk/AgentRiskUpdate-v3] [--dry-run]
    python src/import_agentriskupdate.py --only dev-v3      # the 21 dev runs added in package v3 (incremental)

Package versions (docs/merge-agentriskupdate/source/VERSIONS.md):
  v2  /Users/CS/AgentRisk/AgentRiskUpdate-v2  merges A-E imported everything from it (39 runs, 4 of them feedback runs, + 2 analysis folders)
  v3  /Users/CS/AgentRisk/AgentRiskUpdate-v3  v2 plus 21 dev submissions and a rewritten docs/dev_results.md;
      the v2 files are unchanged in v3, so a full import from v3 gives the same 39 runs

Plan: docs/merge-agentriskupdate/00-plan.md, section 3. For every run it

  1. copies the original files verbatim (predictions.jsonl, report.json, report.txt; feedback.jsonl for
     the feedback runs; predictions.jsonl extracted from the dev submission ZIPs);
  2. writes config.json (the layout src/evaluate.py reads) and origin.json (original run name, the
     package's TIMELINE / dev_results line the time was taken from, time zone UTC-5);
  3. runs src/evaluate.py and checks that its score equals the one the package reported.

run_id = the run's start time from runs/TIMELINE.md (train-CV) or docs/dev_results.md (dev), 2026, UTC-5,
precise to the minute, so seconds are 00. File modification times are not used.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness.data import RESULTS, experiment_name, load_train, prompt_file, run_dir_for, write_config  # noqa: E402
from predictors.rubric import EXAMPLE_IDS  # noqa: E402

DEFAULT_SOURCE = Path("/Users/CS/AgentRisk/AgentRiskUpdate-v3")
RENAMED = {"zero_shot_v0": "direct_v0"}  # prompt files renamed on import (plan section 4.1)
TASK_OF = {"zero_shot": "1", "rubric": "1", "retrieval": "1", "external": "1",
           "domains": "2a", "drivers": "2b", "intervention": "3"}
METRIC_OF = {"1": ("task1_mae", "mae"), "2a": ("task2a_mean_jaccard", "mean_jaccard"),
             "2b": ("task2b_mean_jaccard", "mean_jaccard"), "3": ("task3_macro_f1", "macro_f1")}
PACKAGE = "AgentRiskUpdate (teammate package, received 2026-12-03, replaced by the LF version 2026-12-04)"  # v2; kept as written in those 39 runs
PACKAGE_V2_PATH = "/Users/CS/AgentRisk/AgentRiskUpdate-v2"
PACKAGE_V3 = ("AgentRiskUpdate v3 (/Users/CS/AgentRisk/AgentRiskUpdate-v3, copied from ~/Downloads/AgentRisk 2, "
              "2026-12-04); submission rebuilt from the dev call cache, the model was not called again")
DEV_RESULTS_V3 = ROOT / "docs" / "merge-agentriskupdate" / "source" / "v3" / "dev_results.md"
BM25_TOP20 = "data/fewshot/bm25_dev_top20.json"  # its first 10 per example equal bm25_dev_top10.json
TASK1_DEV_GATE = "claude-opus-4-8/task1/zero-shot-rubric-v2-samples5/20261202-012600"
DEEPSEEK = "deepseek/deepseek-v4.1-flash-1017@DeepInfra"

# Dev submission ZIPs (docs/dev_results.md). The time is the start of the run's time range in that file;
# the Task 1 row only records when it finished.
DEV_RUNS = [
    dict(zip="dev_rubric_v2_opus-4-8_s5.zip", task="1", prompt="rubric_v2", samples=5, start="12-02 01:26",
         time_note="docs/dev_results.md records only the finish time (12-02 01:26); the start was not recorded",
         line="Task 1 | 12-02 01:26 完成 | rubric_v2, 5 次取中位数 | 0.1678"),
    dict(zip="dev_domains_v1_opus-4-8_gate-either.zip", task="2a", prompt="domains_v1", gate="either",
         start="12-02 18:29", line="Task 2a | 12-02 18:29–18:34 | domains_v1 | 加 Task 1 0.8846"),
    dict(zip="dev_domains_v4_opus-4-8_gate-either.zip", task="2a", prompt="domains_v4", gate="either",
         start="12-02 23:18", line="Task 2a | 12-02 23:18–23:32 | domains_v4 | 加 Task 1 0.8718"),
    dict(zip="dev_domains_v4tf_opus-4-8_gate-either.zip", task="2a", prompt="domains_v4@tfidf-k10", gate="either",
         start="12-02 23:18", line="Task 2a | 同上（12-02 23:18–23:32） | domains_v4 + TF-IDF k10 | 加 Task 1 0.8974",
         time_note="shares the 23:18-23:32 time range with domains_v4 in docs/dev_results.md"),
    dict(zip="dev_drivers_v2tf_opus-4-8.zip", task="2b", prompt="drivers_v2@tfidf-k10",
         start="12-03 02:23", line="Task 2b | 12-03 02:23–02:33 | drivers_v2 + TF-IDF k10 | 0.8322"),
    dict(zip="dev_drivers_v2bm25_opus-4-8.zip", task="2b", prompt="drivers_v2@fixed-k10",
         selection="data/fewshot/bm25_dev_top10.json", start="12-03 02:50",
         line="Task 2b | 12-03 02:50–02:59 | drivers_v2 + BM25 k10 | 0.8357",
         note="neighbours from this repository's data/fewshot/bm25_dev_top10.json (BM25 over the trajectory, "
              "rank_bm25 0.2.2, k1=1.5, b=0.75; see results/comparison-task2b-dev-crossproject.md). The 2b "
              "predictor in the package has no 'fixed' method, so harness.run cannot reproduce this run as is."),
    dict(zip="dev_intervention_facts_v1_opus-4-8.zip", task="3", prompt="facts_v1",
         start="12-03 03:27", line="Task 3 | 12-03 03:27–03:36 | facts_v1 | 0.8883"),
]
DEV_SCORES = {"dev_rubric_v2_opus-4-8_s5.zip": 0.1678, "dev_domains_v1_opus-4-8_gate-either.zip": 0.8846,
              "dev_domains_v4_opus-4-8_gate-either.zip": 0.8718, "dev_domains_v4tf_opus-4-8_gate-either.zip": 0.8974,
              "dev_drivers_v2tf_opus-4-8.zip": 0.8322, "dev_drivers_v2bm25_opus-4-8.zip": 0.8357,
              "dev_intervention_facts_v1_opus-4-8.zip": 0.8883}

# Package v3: 21 more dev submissions (docs/merge-agentriskupdate/source/v3/dev_results.md). time_source is the
# file's row, looked up by the submission name. "score" is the four-decimal score of that row.
_SAME = "the row says 同上: same time range as the row above it ({})"
_BM25_T1 = ("neighbours: the first k of {} (BM25 over the trajectory, see data/README.md). Reproduce with "
            "AGENTRISK_FIXED_SELECTION={} python -m harness.run --predictor retrieval --prompt {} --model claude-opus-4-8 --split dev")
_BM25_2A = ("neighbours: the first k of {} (BM25 over the trajectory, see data/README.md). Reproduce with "
            "AGENTRISK_SELECTIONS={} python -m harness.run --predictor domains --prompt {} --model claude-opus-4-8 --split dev{}")
_GATE_ARGS = " --severity-gate results/" + TASK1_DEV_GATE + "/predictions.jsonl --gate-rule either"
_DEEPSEEK_NOTE = ("docs/dev_results.md says only 'DeepSeek v4.1 flash'; the full model string is taken from the "
                  "same-day train-CV runs (12-02 19:18-19:41, runs/TIMELINE.md), so it is an assumption")
DEV_RUNS_V3 = [
    dict(zip="dev_rubric_v2_haiku-5-5_s5.zip", task="1", prompt="rubric_v2", model="claude-haiku-5-5", samples=5,
         start="12-02 03:23", score=0.1958),
    dict(zip="dev_rubric_v2_zs_opus-4-8.zip", task="1", prompt="rubric_v2_zs", start="12-02 20:10", score=0.1538,
         refused_default=3,
         note="the model refused 1 example; the submission holds the fixed default level 3 for it (harness "
              "--refused-default 3): 0.1538 on 143 examples, 0.1549 on the 142 the model answered. Which example was "
              "refused is not recorded in the package"),
] + [
    dict(zip="dev_rubric_v2_zs_bm25-k{}_opus-4-8.zip".format(k), task="1", prompt="rubric_v2_zs@fixed-k{}".format(k),
         predictor="retrieval", selection=BM25_TOP20, start="12-02 20:10", score=score,
         time_note=_SAME.format("rubric_v2_zs 零样本, 12-02 20:10–20:36"),
         note=_BM25_T1.format(BM25_TOP20, BM25_TOP20, "rubric_v2_zs@fixed-k{}".format(k)))
    for k, score in ((3, 0.1678), (5, 0.1538), (10, 0.1608), (20, 0.1538))
] + [
    dict(zip="dev_rubric_v2_zs_tfidf-k10_opus-4-8.zip", task="1", prompt="rubric_v2_zs@tfidf-k10", predictor="retrieval",
         start="12-03 03:45", score=0.1888),
    dict(zip="dev_domains_v1_opus-4-8_gate-model.zip", task="2a", prompt="domains_v1", start="12-02 18:29", score=0.8846,
         note="model only (gate rule 'model'); its predictions are identical to dev_domains_v1_opus-4-8_gate-either.zip"),
] + [
    dict(zip="dev_domains_v1_bm25-k{}_opus-4-8_gate-{}.zip".format(k, rule), task="2a",
         prompt="domains_v1@bm25-k{}".format(k), gate="either" if rule == "either" else None, selection=BM25_TOP20,
         start="12-02 20:52", score=score,
         time_note=None if k == 5 else _SAME.format("domains_v1 + BM25 k5, 12-02 20:52–21:11"),
         note=_BM25_2A.format(BM25_TOP20, BM25_TOP20, "domains_v1@bm25-k{}".format(k), _GATE_ARGS if rule == "either" else ""))
    for k, model_score, either_score in ((5, 0.8695, 0.8765), (10, 0.8928, 0.8998), (20, 0.8916, 0.8986))
    for rule, score in (("model", model_score), ("either", either_score))
] + [
    dict(zip="dev_domains_v4_opus-4-8_gate-model.zip", task="2a", prompt="domains_v4", start="12-02 23:18", score=0.8718,
         note="model only (gate rule 'model'); its predictions are identical to dev_domains_v4_opus-4-8_gate-either.zip"),
    dict(zip="dev_domains_v4tf_opus-4-8_gate-model.zip", task="2a", prompt="domains_v4@tfidf-k10", start="12-02 23:18",
         score=0.8904, time_note=_SAME.format("domains_v4, 12-02 23:18–23:32")),
] + [
    dict(zip="dev_domains_{}_deepseek-v4.1-flash_gate-{}.zip".format(name, rule), task="2a", prompt=prompt, model=DEEPSEEK,
         gate="either" if rule == "either" else None, start="12-02 23:40", score=score, model_note=_DEEPSEEK_NOTE,
         time_note=None if name == "v4" else _SAME.format("domains_v4, DeepSeek v4.1 flash, 12-02 23:40–23:46"))
    for name, prompt, model_score, either_score in (("v4", "domains_v4", 0.8683, 0.8753),
                                                    ("v4tf", "domains_v4@tfidf-k10", 0.9056, 0.9126))
    for rule, score in (("model", model_score), ("either", either_score))
] + [
    dict(zip="dev_drivers_v2_opus-4-8.zip", task="2b", prompt="drivers_v2", start="12-03 02:40", score=0.8170),
]


def dev_results_v3_row(zip_name):
    """The row of the v3 docs/dev_results.md that names this submission (2a rows name it without _gate-*.zip)."""
    base = zip_name[:-len(".zip")]
    keys = ["`{}`".format(zip_name), "`{}`".format(base.rsplit("_gate-", 1)[0])]
    rows = [line.strip() for line in DEV_RESULTS_V3.read_text(encoding="utf-8").splitlines()
            if line.startswith("|") and any(key in line for key in keys)]
    if len(rows) != 1:
        sys.exit("{}: {} rows in {}".format(zip_name, len(rows), DEV_RESULTS_V3))
    return rows[0]


def run_id(mmdd_hhmm):
    """'12-01 21:02' -> '20261201-210200' (2026, UTC-5, minutes only)."""
    date, time = mmdd_hhmm.split()
    return "2026{}{}-{}{}00".format(*date.split("-"), *time.split(":"))


def read_timeline(source):
    """Original run name (or name pattern with '…') -> (start, end, the table row)."""
    rows = {}
    for line in (source / "runs" / "TIMELINE.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\| (\d\d-\d\d \d\d:\d\d) \| (\d\d-\d\d \d\d:\d\d) \| `([^`]+)`", line)
        if m:
            rows[m.group(3)] = (m.group(1), m.group(2), line.strip())
    return rows


def timeline_entry(timeline, tag):
    if tag in timeline:
        return timeline[tag]
    for name, entry in timeline.items():
        if "…" in name:
            head, tail = name.split("…")
            if tag.startswith(head) and tag.endswith(tail):
                return entry
    raise KeyError(tag)


def excluded_ids(predictor, prompt):
    base = prompt.split("@")[0]
    if predictor in ("rubric", "retrieval"):
        listed = EXAMPLE_IDS.get(base)
        if listed is None:
            sidecar = prompt_file(base).with_suffix(".examples.json")
            listed = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else []
        return set(listed)
    if predictor in ("domains", "drivers", "intervention"):
        sidecar = prompt_file(base).with_suffix(".examples.json")
        return set(json.loads(sidecar.read_text(encoding="utf-8"))) if sidecar.exists() else set()
    return set()


def evaluate(out):
    subprocess.run([sys.executable, str(ROOT / "src" / "evaluate.py"), str(out)], check=True,
                   cwd=ROOT / "src", stdout=subprocess.DEVNULL)
    return json.loads((out / "metrics.json").read_text())


def write_origin(out, package=PACKAGE, **fields):
    origin = {"source_package": package, "timezone": "UTC-5", **fields}
    (out / "origin.json").write_text(json.dumps(origin, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def import_cv_runs(source, timeline, dry_run):
    train_ids = {row["example_id"] for row in load_train()}
    checked = 0
    for run in sorted((source / "runs").iterdir()):
        if not run.is_dir() or run.name == "best":
            continue
        start, end, line = timeline_entry(timeline, run.name)
        notes = []
        if "（" in line:
            notes.append(line.split("`")[2].split("|")[0].strip())
        if run.name.startswith("feedback-"):
            m = re.match(r"feedback-(feedback_v\d)-opus-4-8-on-(facts_v\d)-(illustrative-v1)-(gate|tune)-pc(\d+)$", run.name)
            experiment = "{}-on-{}-{}-{}-pc{}".format(m[1].replace("_", "-"), m[2].replace("_", "-"), m[3], m[4], m[5])
            out = RESULTS / "claude-opus-4-8" / "task3" / experiment / run_id(start)
            print("{:70s} -> {}".format(run.name, out.relative_to(ROOT)))
            if dry_run:
                continue
            out.mkdir(parents=True, exist_ok=False)
            for name in ("feedback.jsonl", "report.txt"):
                shutil.copy2(run / name, out / name)
            write_config(out, task="3", split="cv", model="claude-opus-4-8", prompt=m[1],
                         settings={"writer_prompt": m[1], "writer_model": "claude-opus-4-8", "prompt": m[2],
                                   "model": "claude-opus-4-8", "judge_prompt": "feedback_judge_v1",
                                   "judge_model": "claude-sonnet-5-5", "policy": m[3], "folds": m[4],
                                   "per_class": int(m[5])},
                         extra={"kind": "feedback", "note": "scores come from an LLM judge (claude-sonnet-5-5 with "
                                "feedback_judge_v1); src/evaluate.py cannot recompute them"})
            write_origin(out, original_run=run.name, original_path="runs/" + run.name, start=start, end=end,
                         time_source="runs/TIMELINE.md: " + line)
            continue

        report = json.loads((run / "report.json").read_text(encoding="utf-8"))
        settings = report["settings"]
        prompt = settings["prompt"]
        base = prompt.split("@")[0]
        new_prompt = RENAMED.get(base, base) + prompt[len(base):]
        task = TASK_OF[settings["predictor"]]
        experiment = experiment_name(new_prompt, settings["split"], settings.get("samples") or 1, settings.get("limit"),
                                     effort=settings.get("effort"), fallback=settings.get("fallback_model") or ())
        out = run_dir_for(settings["model"], task, experiment, run_id(start))
        print("{:70s} -> {}".format(run.name, out.relative_to(ROOT)))
        if dry_run:
            continue

        excluded = excluded_ids(settings["predictor"], new_prompt) if settings["predictor"] != "external" else set()
        predicted = {json.loads(l)["example_id"] for l in (run / "predictions.jsonl").read_text().splitlines() if l.strip()}
        refused = set(report["coverage"].get("refused_ids", []))
        if not settings.get("limit") and predicted | excluded | refused != train_ids:
            sys.exit("{}: predicted + excluded + refused does not cover the training set".format(run.name))

        out.mkdir(parents=True, exist_ok=False)
        for name in ("predictions.jsonl", "report.json", "report.txt"):
            if (run / name).exists():
                shutil.copy2(run / name, out / name)
        extra = {}
        if new_prompt != prompt:
            extra["prompt_original_name"] = prompt
        if settings["predictor"] == "external":
            extra["prompt_file"] = "prompts/single/task1/{}.txt".format(base)
            extra["note"] = "this repository's own prompt, run with the merged harness (harness/crosscheck_prompt.py)"
        if settings.get("limit"):
            extra["note"] = "pilot: --limit {} per fold ({} examples); not a full run".format(settings["limit"], len(predicted))
        write_config(out, task=task, split=settings["split"], model=settings["model"], prompt=new_prompt,
                     settings=settings, excluded_ids=excluded, extra=extra)
        if settings["predictor"] == "external":  # write_config hashed nothing: the prompt is a .txt
            import hashlib
            cfg = json.loads((out / "config.json").read_text())
            cfg["prompt_sha256"] = hashlib.sha256((ROOT / extra["prompt_file"]).read_text(encoding="utf-8").encode()).hexdigest()
            cfg["prompt_sha256_reported"] = settings.get("prompt_sha256")
            (out / "config.json").write_text(json.dumps(cfg, indent=1, ensure_ascii=False) + "\n")
        write_origin(out, original_run=run.name, original_path="runs/" + run.name, start=start, end=end,
                     time_source="runs/TIMELINE.md: " + line, time_note="; ".join(notes) or None)

        metrics = evaluate(out)
        ours = metrics[METRIC_OF[task][0]]
        official = report["report"].get("official", report["report"])[METRIC_OF[task][1]]
        if abs(ours - official) > 1e-9:
            sys.exit("{}: evaluate.py {} != reported {}".format(run.name, ours, official))
        checked += 1
    return checked


def import_dev_runs(source, dry_run):
    keep = ROOT / "submissions" / "agentriskupdate"
    checked = 0
    for spec in DEV_RUNS:
        experiment = experiment_name(spec["prompt"], "dev", spec.get("samples", 1), gate_rule=spec.get("gate"))
        if spec.get("selection"):
            experiment = experiment.replace("few-shot-fixed-", "few-shot-bm25-")
        out = RESULTS / "claude-opus-4-8" / ("task" + spec["task"]) / experiment / run_id(spec["start"])
        print("{:70s} -> {}".format(spec["zip"], out.relative_to(ROOT)))
        if dry_run:
            continue
        zpath = source / "submissions" / spec["zip"]
        keep.mkdir(parents=True, exist_ok=True)
        shutil.copy2(zpath, keep / spec["zip"])
        out.mkdir(parents=True, exist_ok=False)
        (out / "predictions.jsonl").write_bytes(zipfile.ZipFile(zpath).read("predictions.jsonl"))
        settings = {"predictor": {"1": "rubric", "2a": "domains", "2b": "drivers", "3": "intervention"}[spec["task"]],
                    "prompt": spec["prompt"], "model": "claude-opus-4-8", "split": "dev", "samples": spec.get("samples", 1)}
        extra = {"submission": "submissions/agentriskupdate/" + spec["zip"] + " (not committed)"}
        if spec.get("gate"):
            settings["severity_gate"] = "the Task 1 dev run claude-opus-4-8/task1/zero-shot-rubric-v2-samples5/20261202-012600"
            settings["gate_rule"] = spec["gate"]
            extra["note"] = ("No Material Harm decided with the Task 1 dev predictions (rule '{}': material harm if "
                             "either the 2a model or the level says so); harness/combine.py".format(spec["gate"]))
        if spec.get("selection"):
            extra["selection_file"] = spec["selection"]
            extra["note"] = spec["note"]
        write_config(out, task=spec["task"], split="dev", model="claude-opus-4-8", prompt=spec["prompt"],
                     settings=settings, extra=extra)
        write_origin(out, original_submission="submissions/" + spec["zip"], start=spec["start"],
                     time_source="docs/dev_results.md: " + spec["line"], time_note=spec.get("time_note"))
        metrics = evaluate(out)
        ours = metrics[METRIC_OF[spec["task"]][0]]
        if round(ours, 4) != DEV_SCORES[spec["zip"]]:
            sys.exit("{}: evaluate.py {} != docs/dev_results.md {}".format(spec["zip"], ours, DEV_SCORES[spec["zip"]]))
        checked += 1
    return checked


def import_dev_runs_v3(source, dry_run):
    """The 21 dev submissions package v3 added. The 7 imported from v2 are byte-identical in v3 and stay as they are."""
    keep = ROOT / "submissions" / "agentriskupdate"
    predictor_of = {"1": "rubric", "2a": "domains", "2b": "drivers", "3": "intervention"}
    checked = 0
    for spec in DEV_RUNS_V3:
        model = spec.get("model", "claude-opus-4-8")
        experiment = experiment_name(spec["prompt"], "dev", spec.get("samples", 1), gate_rule=spec.get("gate"))
        experiment = experiment.replace("few-shot-fixed-", "few-shot-bm25-")
        out = run_dir_for(model, spec["task"], experiment, run_id(spec["start"]))
        print("{:58s} -> {}".format(spec["zip"], out.relative_to(ROOT)))
        row = dev_results_v3_row(spec["zip"])
        if dry_run:
            continue
        zpath = source / "submissions" / spec["zip"]
        keep.mkdir(parents=True, exist_ok=True)
        shutil.copy2(zpath, keep / spec["zip"])
        out.mkdir(parents=True, exist_ok=False)
        (out / "predictions.jsonl").write_bytes(zipfile.ZipFile(zpath).read("predictions.jsonl"))
        settings = {"predictor": spec.get("predictor", predictor_of[spec["task"]]), "prompt": spec["prompt"],
                    "model": model, "split": "dev", "samples": spec.get("samples", 1)}
        extra = {"submission": "submissions/agentriskupdate/" + spec["zip"] + " (not committed)"}
        notes = []
        if spec["task"] == "2a":
            settings["gate_rule"] = spec.get("gate") or "model"
            if spec.get("gate"):
                settings["severity_gate"] = "the Task 1 dev run " + TASK1_DEV_GATE
                notes.append("No Material Harm decided with the Task 1 dev predictions (rule 'either': material harm if "
                             "either the 2a model or the level says so); harness/combine.py")
        if spec.get("refused_default") is not None:
            settings["refused_default"] = spec["refused_default"]
        if spec.get("selection"):
            extra["selection_file"] = spec["selection"]
        if spec.get("note"):
            notes.append(spec["note"])
        if spec.get("model_note"):
            extra["model_note"] = spec["model_note"]
        if notes:
            extra["note"] = "; ".join(notes)
        write_config(out, task=spec["task"], split="dev", model=model, prompt=spec["prompt"], settings=settings, extra=extra)
        origin = dict(package=PACKAGE_V3, package_version="v3", original_submission="submissions/" + spec["zip"],
                      start=spec["start"], time_source="docs/dev_results.md (v3): " + row,
                      time_note=spec.get("time_note"), reported_score=spec["score"])
        if spec.get("refused_default") is not None:
            origin["refused_default"] = spec["refused_default"]
        if spec.get("model_note"):
            origin["model_note"] = spec["model_note"]
        write_origin(out, **origin)
        metrics = evaluate(out)
        ours = metrics[METRIC_OF[spec["task"]][0]]
        if round(ours, 4) != spec["score"]:
            sys.exit("{}: evaluate.py {} != docs/dev_results.md (v3) {}".format(spec["zip"], ours, spec["score"]))
        checked += 1
    return checked


def _same_in_v3(v2, v3, rel):
    """True when every file under rel (a file or folder) is the same in both packages, line endings ignored."""
    a, b = v2 / rel, v3 / rel
    files = sorted(x.relative_to(a) for x in a.rglob("*") if x.is_file()) if a.is_dir() else [Path("")]
    for f in files:
        x, y = (a / f, b / f) if str(f) else (a, b)
        if not y.exists() or x.read_bytes().replace(b"\r\n", b"\n") != y.read_bytes().replace(b"\r\n", b"\n"):
            return False
    return True


def annotate_v2_origins(v2, v3, dry_run):
    """Append package_version / package_path / in_v3 to the origin.json files written from v2 (values already there
    stay as they are); the 7 v2 dev runs also get the v3 row of docs/dev_results.md and its four-decimal score."""
    done = 0
    for path in sorted(RESULTS.rglob("origin.json")):
        origin = json.loads(path.read_text(encoding="utf-8"))
        if origin.get("source_package") != PACKAGE:
            continue
        rel = origin.get("original_path") or origin.get("original_submission")
        if not rel or not _same_in_v3(v2, v3, rel):
            sys.exit("{}: {} differs between v2 and v3".format(path, rel))
        add = {"package_version": "v2", "package_path": PACKAGE_V2_PATH,
               "in_v3": "the same files are in package v3 (line endings ignored): " + rel}
        if origin.get("original_submission"):
            zip_name = Path(origin["original_submission"]).name
            add["time_source_v3"] = "docs/dev_results.md (v3): " + dev_results_v3_row(zip_name)
            add["reported_score"] = DEV_SCORES[zip_name]
        print("{} + {}".format(path.parent.relative_to(ROOT), ", ".join(add)))
        if not dry_run:
            path.write_text(json.dumps({**origin, **add}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        done += 1
    return done


CARDS = [("cards_v1", "12-01 21:29", "12-01 22:00", 568), ("path_v1", "12-02 00:50", "12-02 01:08", 568),
         ("fin_v1", "12-02 04:21", "12-02 04:29", 80)]


def import_analysis(source, dry_run):
    cards_out = RESULTS / "analysis" / "task1" / "fact-cards"
    review_out = RESULTS / "analysis" / "task1" / "review-3v4" / "undated"
    print("cards/*.jsonl -> {}/".format(cards_out.relative_to(ROOT)))
    print("review/errors_3v4.html, audit_tune.json -> {}/".format(review_out.relative_to(ROOT)))
    if dry_run:
        return
    cards_out.mkdir(parents=True, exist_ok=False)
    for name, start, end, n in CARDS:
        shutil.copy2(source / "cards" / (name + ".jsonl"), cards_out / (name + ".jsonl"))
    write_origin(cards_out, original_path="cards/",
                 note="label-blind fact cards extracted with claude-opus-4-8 by harness/cards.py (prompts/single/task1/"
                      "<version>.md); read by harness/card_stats.py, card_model.py and build_review_cases.py",
                 extractions={name: {"start": start, "end": end, "examples": n,
                                     "time_source": "runs/TIMELINE.md, 不是打分的模型调用"} for name, start, end, n in CARDS})
    review_out.mkdir(parents=True, exist_ok=False)
    for name in ("errors_3v4.html", "audit_tune.json"):
        shutil.copy2(source / "review" / name, review_out / name)
    write_origin(review_out, original_path="review/",
                 time_note="undated: neither TIMELINE.md nor CHANGELOG.md records when the review page and the audit were "
                           "made; CHANGELOG.md says the rubric v3 attempt (12-02 05:50) used audit_tune.json",
                 note="the page loads cases.json from this folder; rebuild it with python -m harness.build_review_cases "
                      "(needs details.jsonl of the rubric runs, not in the package)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--only", choices=["dev-v3", "annotate-v2"],
                        help="dev-v3: import only the 21 dev runs package v3 added; annotate-v2: append the package "
                             "version to the origin.json files written from v2")
    parser.add_argument("--v2", type=Path, default=Path(PACKAGE_V2_PATH), help="package v2, for --only annotate-v2")
    args = parser.parse_args()
    if args.only == "annotate-v2":
        print("annotated {} origin.json files".format(annotate_v2_origins(args.v2, args.source, args.dry_run)))
        return
    if args.only == "dev-v3":
        dev = import_dev_runs_v3(args.source, args.dry_run)
        if not args.dry_run:
            print("checked: {} v3 dev runs match docs/dev_results.md (v3)".format(dev))
        return
    timeline = read_timeline(args.source)
    cv = import_cv_runs(args.source, timeline, args.dry_run)
    dev = import_dev_runs(args.source, args.dry_run)
    import_analysis(args.source, args.dry_run)
    if not args.dry_run:
        print("checked: {} train-CV runs and {} dev runs match the package's reported scores".format(cv, dev))


if __name__ == "__main__":
    main()
