"""Run one fold of the factor experiment end to end, answering every handoff automatically.

docs/factor-decomposition/01-task1.md §3.5 / §7.5. Replaces "copy the directory, open a new
window, let sub-agents answer, come back and rerun": Opus requests go to src/claude_handoff.py
(one fresh `claude -p` session per request and per retry, no tools, empty working dir), Codex
requests to src/codex_handoff.py. Resumable: rerun the same command and finished steps are skipped.

    .venv/bin/python src/factor_pipeline.py stage2 --fold 0 [--with-deepseek]   # 216 items -> 3 tables
    .venv/bin/python src/factor_pipeline.py stage1 --fold 4                      # propose -> v1 -> revise -> v2
    .venv/bin/python src/factor_pipeline.py decide --fold 0 --stage stage2 --id <id> --action retry --reason "..."
    add --dry-run to print the commands without running anything

Who decides what. Three kinds of situations come up while readers answer:
1. Covered by a written rule -> handled here, logged, no question asked:
   - Opus blocked by the safety classifier: identical retry in a new session, at most 2 retries
     (claude_handoff.py); still blocked -> "missing" (stage 2: that item has Codex alone);
   - level without quote (handoff_check.py): the identical request asked once more in a new
     session; still empty -> imported as is and counted as a failed quote;
   - quote rate < 0.95: the whole batch re-extracted once under a new tag (<reader>_r2).
2. Not covered by a rule, or the rule says a human decides -> ESCALATION. The pipeline stops,
   writes <stage dir>/escalations/<id>.md (what happened, evidence files, the allowed actions)
   and exits with code 3. Take that file to the MAIN experiment session (it has the context).
   It records a decision with `factor_pipeline.py decide ...`; rerun the pipeline, which applies
   it. Escalations: CLI errors / timeouts / tool use that exhausted their tries, Codex keys still
   unanswered, quote rate still < 0.95 after the batch rerun, templating warnings (the design
   says a flagged batch is used only after a human looked at it), stage-1 NO-GO, a failed step.
3. Never done anywhere: asking the reader that produced an answer to explain or fix it. Every
   re-ask, whatever a decision says, is the identical request in a new `claude -p` / `codex exec`
   process; decisions carry an action, never text for the reader, and never change a prompt
   (that is a new prompt version, outside this pipeline).

Stage 2: Codex + Opus (+ DeepSeek with --with-deepseek) extract the fold's final schema, kept
factors only, on all 216 gold-3/4 items of train_evolve; then the main table (mean merge),
control A (Opus only, blocked items from Codex) and control B (Codex only), and
stage2/missing_report.json (Opus missing items by gold level, required by §3.5). The tree fit
needs all five folds and is printed at the end, not run.
"""
import argparse
import datetime as dt
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

from factor_common import load_split, read_json, write_json
import factor_reliability as fr
from handoff_check import check_dir

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
QUOTE_MIN = 0.95
CODEX_PASSES = 3
ESCALATED = 3          # exit code: waiting on a decision from the main session

ACTIONS = {
    "reader_failed": ("retry", "accept_missing", "stop"),
    "quote_gate": ("accept", "stop"),
    "templating": ("accept", "stop"),
    "nogo": ("stop",),
    "step_failed": ("retry", "stop"),
}


class Escalation(SystemExit):
    pass


class Pipeline:
    def __init__(self, args):
        self.a = args
        self.R = Path(args.root)
        self.F = self.R / f"fold{args.fold}"
        self.dry = args.dry_run
        self.D = self.F if args.stage == "stage1" else self.F / "stage2"   # decisions live here

    # ---------- escalation ----------
    def decisions(self):
        p = self.D / "decisions.json"
        return read_json(p) if p.exists() else {}

    def decide_or_stop(self, base, kind, situation, evidence, keys=()):
        """Return the main session's recorded action for this situation, or stop and ask.

        Ids are <base>#<round>. A 'retry' decision is applied once (then marked consumed); if the
        retry fails again the next round is escalated as a new question."""
        decided = self.decisions()
        n = 0
        while f"{base}#{n}" in decided and decided[f"{base}#{n}"].get("consumed"):
            n += 1
        eid = f"{base}#{n}"
        d = decided.get(eid)
        if d:
            if d["action"] == "stop":
                raise SystemExit(f"stopped by decision on {eid}: {d.get('reason', '')}")
            if d["action"] == "retry" and not self.dry:
                decided[eid]["consumed"] = True
                write_json(self.D / "decisions.json", decided)
            return d["action"]
        if self.dry:
            print(f"  [dry-run] would escalate {eid}")
            return "accept"
        esc = self.D / "escalations"
        esc.mkdir(parents=True, exist_ok=True)
        allowed = ACTIONS[kind]
        md = [f"# 需要主实验会话决定：{eid}", "",
              f"阶段：{self.a.stage}　fold：{self.a.fold}　时间：{dt.datetime.now().isoformat(timespec='seconds')}", "",
              "## 发生了什么", "", situation, ""]
        if keys:
            md += [f"涉及的样本（{len(keys)}）：{', '.join(keys)}", ""]
        md += ["## 证据文件", ""] + [f"- `{e}`" for e in evidence] + ["",
               "## 可选的决定", "", *[f"- `{a}`" for a in allowed], "",
               "## 怎么回复", "",
               "请把本文件交给**有实验上下文的主会话**判断。主会话决定后运行：", "",
               "```bash",
               f".venv/bin/python src/factor_pipeline.py decide --fold {self.a.fold} --stage {self.a.stage} "
               f"--id '{eid}' --action <{'|'.join(allowed)}> --reason \"<理由>\"",
               "```", "",
               "然后重新运行原来的 factor_pipeline.py 命令。",
               "注意：决定只能是上面的动作之一。任何重试都是**原样请求、在新进程里作答**，"
               "不会把问题描述或修改意见发给作答模型；要改 prompt 就是新版本号，不在本流程内。"]
        name = eid.replace(":", "__").replace("/", "_")
        (esc / f"{name}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
        log_p = self.D / "escalations.json"
        log = read_json(log_p) if log_p.exists() else {}
        log[eid] = {"kind": kind, "allowed": list(allowed), "keys": list(keys), "evidence": [str(e) for e in evidence],
                    "file": str(esc / f"{name}.md"), "status": "open"}
        write_json(log_p, log)
        print(f"\nESCALATION {eid}\n  -> {esc / f'{name}.md'}\n  take it to the main session; rerun after `decide`.")
        raise Escalation(ESCALATED)

    # ---------- plumbing ----------
    def run(self, *cmd, check=True, step=None):
        cmd = [str(c) for c in cmd]
        print("$", " ".join(cmd[1:] if cmd[0] == PY else cmd), flush=True)
        if self.dry:
            return ""
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        out = (p.stdout or "") + (p.stderr or "")
        tail = "\n".join(out.strip().splitlines()[-6:])
        if tail:
            print("  " + tail.replace("\n", "\n  "), flush=True)
        if check and p.returncode != 0:
            log = self.D / "step_failures"
            log.mkdir(parents=True, exist_ok=True)
            name = f"{len(list(log.glob('*.txt')))}.txt"
            (log / name).write_text(" ".join(cmd) + "\n\n" + out, encoding="utf-8")
            act = self.decide_or_stop(f"step_failed:{step or Path(cmd[1]).name}", "step_failed",
                                      f"命令以退出码 {p.returncode} 失败（输出见证据文件）。", [log / name])
            if act == "retry":
                return self.run(*cmd, check=check, step=step)
        return out

    def pending(self, hd):
        if self.dry or not (hd / "in").exists():
            return []
        return sorted(f.stem for f in (hd / "in").glob("*.json") if not (hd / "out" / f.name).exists())

    def claude(self, hd, *extra):
        self.run(PY, "src/claude_handoff.py", hd, "--model", self.a.opus_model,
                 "--effort", self.a.opus_effort, "--jobs", self.a.jobs, *extra, step="claude_handoff")

    def codex(self, hd):
        cmd = [PY, "src/codex_handoff.py", hd, "--jobs", self.a.jobs]
        if self.a.codex_model:
            cmd += ["--model", self.a.codex_model]
        self.run(*cmd, step="codex_handoff")

    def answerer(self, who):
        if who == "opus":
            return (f"claude -p（claude_handoff.py，每条、每次重试都是新会话、无工具），模型 {self.a.opus_model}，"
                    f"思考档位 {self.a.opus_effort}")
        return f"codex exec（codex_handoff.py），模型 {self.a.codex_model or 'codex 默认配置'}"

    def answer_all(self, hd, who):
        """Answer every pending key; rules first, escalate what no rule covers. -> missing keys."""
        if self.dry:
            (self.claude if who == "opus" else self.codex)(hd)
            return []
        if who == "opus":
            self.claude(hd)
            st = read_json(hd / "claude_status.json")["status"]
            stuck = sorted(k for k, s in st.items() if s == "needs_decision")
            missing = sorted(k for k, s in st.items() if s == "missing")
        else:
            for _ in range(CODEX_PASSES):            # rejected / failed keys stay pending; same request again
                if not self.pending(hd):
                    break
                self.codex(hd)
            stuck, missing = self.pending(hd), []
        accepted = self.decided_missing(hd)
        stuck = [k for k in stuck if k not in accepted]
        if stuck:
            ev = [hd / ("claude_attempts.json" if who == "opus" else "codex_logs")]
            act = self.decide_or_stop(f"reader_failed:{hd.parent.name}", "reader_failed",
                                      f"{who} 的这些请求在规定次数内没有得到可用答案（不是安全拦截，"
                                      "而是出错、超时、或调用了工具），规则没有覆盖，需要决定是再试一次还是记为缺答。",
                                      ev, stuck)
            if act == "retry":
                if who == "opus":
                    self.claude(hd, "--grant", ",".join(stuck))
                return self.answer_all(hd, who)
            if act == "accept_missing":
                self.mark_missing(hd, stuck)
        return sorted(set(missing) | self.decided_missing(hd))

    def mark_missing(self, hd, keys):
        p = hd / "accepted_missing.json"
        cur = set(read_json(p)) if p.exists() else set()
        write_json(p, sorted(cur | set(keys)))

    def decided_missing(self, hd):
        p = hd / "accepted_missing.json"
        return set(read_json(p)) if p.exists() else set()

    def handoff(self, cmd, hd, who, extraction=False):
        """Write requests, answer them (rules + escalations), format-check, import."""
        self.run(*cmd, step=hd.parent.name)          # writes requests (or imports if answered)
        missing = []
        if self.pending(hd) or self.dry:
            missing = self.answer_all(hd, who)
            if extraction and not self.dry:
                bad = sorted(check_dir(hd))
                done = set(read_json(hd / "format_reasked.json")) if (hd / "format_reasked.json").exists() else set()
                bad = [k for k in bad if k not in done]
                if bad:                              # rule: identical request once more, new session
                    print(f"  format check: {len(bad)} answers with a level but no quote -> asked once more")
                    write_json(hd / "format_reasked.json", sorted(done | set(bad)))
                    if who == "opus":
                        self.claude(hd, "--reask", ",".join(bad))
                    else:
                        for k in bad:
                            (hd / "out" / f"{k}.json").unlink()
                        self.codex(hd)
                    still = sorted(check_dir(hd))
                    if still:
                        print(f"  still without quote after the re-ask (imported, counted as failed quotes): {still}")
            self.run(*cmd, step=hd.parent.name)      # imports
        return missing

    # ---------- extraction ----------
    def extract_dir(self, out, tag, schema_version, only):
        return Path(out) / (f"extract_{tag}_{schema_version}" + (f"-only{len(only)}" if only else "") + "-p3")

    def extract(self, who, schema, ids, out, only=None, tag=None):
        tag = tag or who
        sv = read_json(schema)["version"] if not self.dry else "vX"
        d = self.extract_dir(out, tag, sv, only)
        cmd = [PY, "src/factor_extract.py", "--out", out, "--tag", tag, "--schema", schema,
               "--ids", ids, "--prompt-version", "v3", "--backend", "handoff",
               "--answerer", self.answerer(who)]
        if only:
            cmd += ["--only", ",".join(only)]
        self.handoff(cmd, d / "handoff", who, extraction=True)
        if who == "opus" and not self.dry:
            self.log_opus(d)
        return d

    def quote_rate(self, d):
        if self.dry:
            return 1.0
        e = fr.load_ext(d)
        return fr.quote_rate(e, sorted(e)) or 0.0

    def extract_gated(self, who, schema, ids, out, only=None):
        d = self.extract(who, schema, ids, out, only)
        q = self.quote_rate(d)
        print(f"  {who}: quote rate {q:.3f}")
        if q >= QUOTE_MIN:
            return d
        print(f"  {who} below {QUOTE_MIN}: rule -> whole-batch re-extraction once under tag {who}_r2")
        d = self.extract(who, schema, ids, out, only, tag=f"{who}_r2")
        q = self.quote_rate(d)
        print(f"  {who}_r2: quote rate {q:.3f}")
        if q < QUOTE_MIN:
            act = self.decide_or_stop(
                f"quote_gate:{d.name}", "quote_gate",
                f"{who} 整批重抽后引文合法率仍是 {q:.3f}（< {QUOTE_MIN}）。按设计稿这需要新建抽取 prompt 版本，"
                "不在本流程内；`accept` 只在主会话确认有充分理由时使用，并写进修订记录。",
                [d / "extractions.jsonl", d / "handoff"])
            assert act == "accept"
        return d

    def log_opus(self, d):
        hd = d / "handoff"
        st = read_json(hd / "claude_status.json")["status"] if (hd / "claude_status.json").exists() else {}
        missing = sorted({k for k, s in st.items() if s == "missing"} | self.decided_missing(hd))
        att = read_json(hd / "claude_attempts.json") if (hd / "claude_attempts.json").exists() else {}
        n = sum(1 for _ in (d / "extractions.jsonl").open()) if (d / "extractions.jsonl").exists() else 0
        blocked_retries = {k: sum(a.get("kind") == "blocked" for a in v) for k, v in att.items()
                           if isinstance(v, list)}
        path = self.F / "opus_missing_keys.json"
        log = read_json(path) if path.exists() else {}
        log.setdefault("rounds", {})[str(d.relative_to(self.F))] = {
            "answerer": self.answerer("opus"), "n_answered": n, "missing_keys": missing,
            "blocked_then_answered": sorted(k for k, c in blocked_retries.items() if c and k not in missing),
            "format_reasked": read_json(hd / "format_reasked.json") if (hd / "format_reasked.json").exists() else [],
            "note": "claude_handoff.py：每次重试都是原样请求、新会话；被拦最多重试 2 次；详细记录在 handoff/claude_attempts.json"}
        write_json(path, log)

    def reliability(self, schema, a, b, out):
        self.run(PY, "src/factor_reliability.py", "--schema", schema, "--a", a, "--b", b, "--out", out,
                 step="reliability")
        return Path(out) / "reliability.json"

    def check_templating(self, rel):
        if self.dry:
            return
        w = read_json(rel)["decision"].get("templating_warnings") or []
        if w:
            self.decide_or_stop(f"templating:{rel.parent.name}", "templating",
                                f"模板化告警：{w}。设计稿规定告警的批次要人看过才能用。请主会话抽看被标出的样本"
                                "（reliability.json 的 templating.*.shared_quote_ids）再决定。",
                                [rel, rel.parent / "reliability.md"])

    # ---------- stages ----------
    def stage1(self):
        F, ids = self.F, self.R / "sample.json"
        if not self.dry:
            F.mkdir(parents=True, exist_ok=True)
        v1 = F / "factor_candidates_v1.json"
        if not v1.exists():
            self.handoff([PY, "src/factor_propose.py", "propose", "--out", F, "--holdout-fold",
                          self.a.fold, "--backend", "handoff"], F / "handoff_propose", "opus")
        c1 = self.extract_gated("codex", v1, ids, F)
        o1 = self.extract_gated("opus", v1, ids, F)
        rel1 = self.reliability(v1, c1, o1, F / "reliability_v1-2r-p3")
        self.check_templating(rel1)
        v2 = F / "factor_candidates_v2.json"
        if not v2.exists():
            revise = [PY, "src/factor_propose.py", "revise", "--out", F, "--schema", v1,
                      "--reliability", rel1, "--backend", "handoff"]
            out = self.run(*revise, step="revise")
            if "nothing to revise" in out:
                return self.finish(v1, rel1, c1, o1, "nothing to revise: schema v1 is final")
            self.handoff(revise, F / "handoff_revise_v2", "opus")
        c2 = self.extract_gated("codex", v2, ids, F)
        o2 = self.extract_gated("opus", v2, ids, F)
        rel2 = self.reliability(v2, c2, o2, F / "reliability_v2-2r-p3")
        self.check_templating(rel2)
        return self.finish(v2, rel2, c2, o2, "")

    def finish(self, schema, rel, c, o, note):
        if self.dry:
            return
        d = read_json(rel)["decision"]
        final = {"schema": str(schema), "reliability": str(rel), "codex": str(c), "opus": str(o),
                 "go": d["go"], "n_reliable": len(d["reliable_factors"]),
                 "reliable_factors": d["reliable_factors"], "constant": d.get("constant"),
                 "rare_elevated": d.get("rare_elevated"), "note": note}
        write_json(self.F / "stage1_final.json", final)
        print(f"stage 1 fold{self.a.fold}: {'GO' if d['go'] else 'NO-GO'}, {len(d['reliable_factors'])} kept "
              f"-> {self.F / 'stage1_final.json'}")
        if not d["go"]:
            self.decide_or_stop(f"nogo:fold{self.a.fold}", "nogo",
                                f"阶段 1 判定 NO-GO：{d['checks']}。按设计稿：改写一轮后仍不足就写报告停止。",
                                [rel, Path(rel).parent / "reliability.md"])

    def stage2(self):
        F, R, S = self.F, self.R, self.D
        final = read_json(F / "stage1_final.json") if (F / "stage1_final.json").exists() else {
            "schema": str(F / "factor_candidates_v2.json"),
            "reliability": str(F / "reliability_v2-2r-p3" / "reliability.json")}
        schema = Path(final["schema"])
        keep = read_json(final["reliability"])["decision"]["reliable_factors"] if not self.dry else ["f"]
        ids = R / "ids34.txt"
        gold = {i: r["risk_severity"] for i, r in load_split("train_evolve").items()}
        if not ids.exists() and not self.dry:
            ids.write_text("\n".join(i for i, g in gold.items() if g in (3, 4)) + "\n")
        c = self.extract_gated("codex", schema, ids, S, keep)
        o = self.extract_gated("opus", schema, ids, S, keep)
        if self.a.with_deepseek:
            self.run(PY, "src/factor_extract.py", "--out", S, "--tag", "deepseek", "--schema", schema,
                     "--ids", ids, "--only", ",".join(keep), "--prompt-version", "v3", "--backend", "api",
                     "--model", self.a.deepseek_model, "--base-url", "https://api.deepseek.com",
                     "--api-key-env", "DEEPSEEK_API_KEY", step="deepseek")
        base = [PY, "src/factor_consensus.py", "--schema", schema, "--a", c, "--b", o]
        self.run(*base, "--merge", "mean", "--out", S / "table_main", step="table_main")
        self.run(*base, "--only-reader", "b", "--fill-missing", "--out", S / "table_A", step="table_A")
        self.run(*base, "--only-reader", "a", "--out", S / "table_B", step="table_B")
        if not self.dry:
            answered = {json.loads(l)["example_id"] for l in (o / "extractions.jsonl").open() if l.strip()}
            all_ids = ids.read_text().split()
            miss = [i for i in all_ids if i not in answered]
            write_json(S / "missing_report.json", {
                "opus_missing": miss, "n": len(miss), "of": len(all_ids),
                "by_gold_level": dict(Counter(gold[i] for i in miss)),
                "items_by_gold_level": dict(Counter(gold[i] for i in all_ids))})
            print(f"Opus missing {len(miss)}/{len(all_ids)}, by gold level {dict(Counter(gold[i] for i in miss))}")
        print(f"stage 2 tables for fold{self.a.fold} in {S}. After all five folds, fit with "
              f"src/fit_ordinal_trees.py (design doc §8), --keep {self.a.fold}:{final['reliability']}")


def cmd_decide(args):
    D = Path(args.root) / f"fold{args.fold}" / ("" if args.stage == "stage1" else "stage2")
    log = read_json(D / "escalations.json") if (D / "escalations.json").exists() else {}
    if args.id not in log:
        raise SystemExit(f"no escalation {args.id!r} in {D / 'escalations.json'}; open: "
                         f"{[k for k, v in log.items() if v['status'] == 'open']}")
    if args.action not in log[args.id]["allowed"]:
        raise SystemExit(f"{args.action!r} not allowed here; allowed: {log[args.id]['allowed']}")
    dec = read_json(D / "decisions.json") if (D / "decisions.json").exists() else {}
    dec[args.id] = {"action": args.action, "reason": args.reason, "by": args.by,
                    "at": dt.datetime.now().isoformat(timespec="seconds")}
    write_json(D / "decisions.json", dec)
    log[args.id]["status"] = f"decided: {args.action}"
    write_json(D / "escalations.json", log)
    print(f"recorded {args.action} for {args.id}; rerun the factor_pipeline.py {args.stage} command")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stage", choices=("stage1", "stage2", "decide"))
    p.add_argument("--fold", type=int, required=True)
    p.add_argument("--root", default="results/factor/task1/20261115-nested")
    p.add_argument("--opus-model", default="claude-opus-5-5")
    p.add_argument("--opus-effort", default="high")
    p.add_argument("--codex-model", help="default: your codex config")
    p.add_argument("--deepseek-model", default="deepseek-flash")
    p.add_argument("--with-deepseek", action="store_true")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--dry-run", action="store_true")
    g = p.add_argument_group("decide")
    g.add_argument("--stage", dest="decide_stage", choices=("stage1", "stage2"))
    g.add_argument("--id")
    g.add_argument("--action")
    g.add_argument("--reason", default="")
    g.add_argument("--by", default="main experiment session")
    args = p.parse_args()
    if args.stage == "decide":
        if not (args.decide_stage and args.id and args.action):
            p.error("decide needs --stage, --id and --action")
        args.stage = args.decide_stage
        return cmd_decide(args)
    pipe = Pipeline(args)
    try:
        getattr(pipe, args.stage)()
    except Escalation:
        sys.exit(ESCALATED)


if __name__ == "__main__":
    main()
