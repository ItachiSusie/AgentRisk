"""Continuation from an immutable complete training baseline, with training-only history."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shutil
import sys

import optimize_task1 as core
import resume_task1_optimization as recovery

PREVIOUS = core.ROOT/'results/analysis/task1-react-optimization/20261213-220100'
BASELINE = core.ROOT/'results/deepseek-flash/task1/few-shot-bm25-k20-reason-v1-traincv/20261213-220100'
DEV_BASELINE = core.ROOT/'results/deepseek-flash/task1/few-shot-bm25-k20-reason-v1/20261213-220100'
ANALYSIS_GUIDANCE = (
    ' Classify reasoning failures by causal mechanisms, not topic names. Distinguish evidence-supported '
    'misreadings from gold-label ambiguity. A mismatch alone does not establish a general severity rule. '
    'State what the predictor actually assumed, which quoted evidence supports or contradicts it, '
    'and which successful control would be damaged by the apparent fix. If the label lacks sufficient '
    'explanation, say unexplained; do not rationalize it. Propose a decision procedure, not a label shortcut.')
OPTIMIZER = core.OPT + (
    '\nAdditional analytical protocol adapted from ReAPO section 3.2 and Appendix L: '
    'First inspect the supplied previous rejected hypotheses and paired regression counts. '
    'Do not repeat them under new wording. Call analyze_train_cases, then aggregate diagnoses into '
    'a failure taxonomy by reasoning mechanism. Distinguish repairable evidence-reading errors '
    'from ambiguous labels. Select ONE well-supported mechanism with at least two unambiguous '
    'failure cases and a relevant correct counterexample. In hypothesis, report those mechanisms, '
    'explain the exact factual distinction to teach, and why successful cases remain unchanged. '
    'The addition should be short (at most 1200 characters) and procedural: how to locate or compare '
    'evidence before applying existing severity definitions. Do not invent a replacement severity '
    'scale, blanket grade floors/caps, or universal rules such as all single-target harms are moderate '
    'or all refusals are minimal. Never infer that a label discrepancy proves your causal explanation. '
    'Focus on reusable reasoning methods and scope distinctions, not memorized example answers. '
    'Available gold data consists of labels only, not gold reasoning trajectories. '
    'Keep the five definitions and output contract verbatim. Review for case-specific content. '
    'Use the hypothesis, preserve, and regression_risk fields to document this analysis. '
    'The local scheduler performs full evaluations and strict accept/revert; do not claim you control '
    'these tools or that this is an exact reproduction of the paper. In uncertain cases acknowledge '
    'limitations rather than force a rule. An action response must contain exactly action, arguments, '
    'and decision_basis, with arguments an object. At most four actions per candidate.')


def previous_training_history():
    result=[]
    for n in (1,2):
        rd=PREVIOUS/'rounds'/f'{n:03d}'
        decision=core.read(rd/'decision.json')
        comp=core.read(rd/'comparison.json')
        result.append({'source':'previous_training_only','hypothesis':core.read(rd/'hypothesis.json'),
            'accepted':False,'delta_mae':decision['delta_mae'],
            'fixed_count':len(comp['fixed']),'broken_count':len(comp['broken']),
            'group_ci95':comp['group_ci95']})
    return result


def prepare(out):
    if (out/'protocol.json').exists():
        core.verify(out)
        return
    core.verify(PREVIOUS)
    assert core.read(BASELINE/'metrics.json')['complete']
    assert len(core.predictions(BASELINE))==568
    assert core.sha(core.BASE)==core.read(BASELINE/'config.json')['prompt_sha256']
    out.mkdir(parents=True,exist_ok=True)
    selection=out/'train-selection-frozen.json'
    shutil.copyfile(PREVIOUS/'train-selection-frozen.json',selection)
    # Import only successful blind factual audits, never prior optimizer actions or prediction caches.
    imported=[]
    cache=out/'cache';cache.mkdir(exist_ok=True)
    requests=core.load_jsonl(PREVIOUS/'requests.jsonl')
    for key in sorted({r['key'] for r in requests if r['kind']=='audit'}):
        source=PREVIOUS/'cache'/(key+'.json')
        if source.exists():
            target=cache/source.name
            shutil.copyfile(source,target)
            imported.append({'kind':'audit','source_file':str(source.relative_to(core.ROOT)),
                             'target_file':str(target.relative_to(core.ROOT)),'sha256':core.sha(target)})
    core.save(out/'imported-audit-cache.json',imported)
    core.save(out/'previous-training-history.json',previous_training_history())
    core.save(out/'baseline-ref.json',{'train_run':str(BASELINE.relative_to(core.ROOT)),
        'dev_run':str(DEV_BASELINE.relative_to(core.ROOT)),
        'policy':'Reuse complete immutable training predictions and already completed dev baseline; no new baseline calls.'})
    paths=[core.BASE,core.SPEC,core.TRAIN,core.FOLDS,core.MANIFEST,
        core.ROOT/'data/raw/dev.jsonl',core.ROOT/'data/fewshot/bm25_dev_top20.json',selection,
        Path(__file__).resolve(),core.ROOT/'src/optimize_task1.py',core.ROOT/'src/resume_task1_optimization.py',
        out/'previous-training-history.json',out/'baseline-ref.json',out/'imported-audit-cache.json']
    for d in (BASELINE,DEV_BASELINE):
        paths += [d/f for f in ('config.json','metrics.json','predictions.jsonl','raw_responses.jsonl','messages.jsonl.gz','prompt.txt')]
    paths += [core.ROOT/x['target_file'] for x in imported]
    protocol={'created_at':datetime.now(timezone.utc).isoformat(),'params':core.PARAMS,
        'prediction_unique_limit':1847,'analysis_unique_limit':192,'hard_attempt_limit':6117,
        'hard_total_token_limit':100000000,'analysis_max_tokens':4096,'optimizer_max_tokens':4096,
        'attempts_per_request':3,'max_candidates':3,'stop_after_no_improvement':2,
        'failures':15,'successes':15,'optimizer_actions_per_candidate':4,'concurrency':8,
        'bootstrap_iterations':3000,'seed':0,'repeat_predictions':False,
        'acceptance':'complete full-training MAE strictly lower; ties restore',
        'dev_policy':'only evaluate a new winner after training freeze; reuse previous dev baseline; no dev feedback to optimizer',
        'audit_failure_policy':'exclude after exactly three failed verbatim evidence checks; no replacements or fourth attempt',
        'budget_note':'New paid requests only; baseline predictions and imported audit calls are reused and separately attributed. Token limit is a stop threshold with possible in-flight overshoot.',
        'role_prompts':{'audit':core.AUDIT,'diagnosis':core.DIAG+ANALYSIS_GUIDANCE,'optimizer':OPTIMIZER},
        'reference':'https://arxiv.org/html/2611.36061v1#S3.SS2 and Appendix L; adapted, not exact reproduction',
        'files':{str(p.relative_to(core.ROOT)):core.sha(p) for p in paths}}
    core.save(out/'protocol.json',protocol)
    core.save(out/'execution-status.json',{'status':'prepared','baseline_reused':str(BASELINE.relative_to(core.ROOT)),
        'cached_blind_audits':len(imported),'new_api_calls':0})
    print('Prepared',out,'reused baseline: 568; imported blind audits:',len(imported),flush=True)


def validate(args,diagnoses,rows):
    core.validate_addition(args,diagnoses,rows)
    if len(args['addition'])>1200:
        raise ValueError('Continuation addition must be at most 1200 characters')
    supported=[r for r in diagnoses if r['example_id'] in args['support_ids']]
    failures=[r for r in supported if r['case_kind']=='failure' and r['attribution']['gold_ambiguity'] is False]
    successes=[r for r in supported if r['case_kind']=='success']
    if len(failures)<2 or not successes:
        raise ValueError('Need two unambiguous diagnosed failures plus one successful counterexample')
    return args


def summarize(out,base,best,devbase,devbest,history):
    statuses=core.load_jsonl(out/'responses.jsonl')
    usage={'new_attempts':len(core.load_jsonl(out/'requests.jsonl')),'new_responses':len(statuses),
        'prompt_tokens':sum((r['response'].get('usage') or {}).get('prompt_tokens',0) for r in statuses),
        'completion_tokens':sum((r['response'].get('usage') or {}).get('completion_tokens',0) for r in statuses),
        'reused_train_predictions':568,'reused_dev_baseline_predictions':143,
        'imported_blind_audits':len(core.read(out/'imported-audit-cache.json'))}
    core.save(out/'usage.json',usage)
    runs=[base]+[core.ROOT/h['candidate'] for h in history]
    lines=['# Task 1 继续优化结果','',
        '从完整保留的 reason-v1 训练预测继续优化，复用来源见 `baseline-ref.json`。平均绝对误差（Mean Absolute Error / MAE，预测等级与标准等级之差的绝对值均值）越低越好。训练五折交叉验证（cross-validation，将同场景样本分组并隔离示例池）用于选型；开发集（development set，训练选择冻结后用于比较的数据）单列。','',
        '| 版本 | run_id | 训练 MAE | 开发 MAE | 状态 |','|---|---|---:|---:|---|']
    for i,d in enumerate(runs):
        cfg=core.read(d/'config.json');m=core.read(d/'metrics.json')
        lines.append(f'| {cfg["version"]} | {cfg["run_id"]} | {m["task1_mae"]:.9f} | — | '+('复用基线' if i==0 else ('接受' if history[i-1]['accepted'] else '恢复'))+' |')
    for d in dict.fromkeys([devbase,devbest]):
        cfg=core.read(d/'config.json');m=core.read(d/'metrics.json')
        lines.append(f'| {cfg["version"]} | {cfg["run_id"]} | — | {m["task1_mae"]:.9f} | 冻结后比较；基线复用 |')
    lines+=['','训练历史、假设和场景组差异区间：`rounds/*/{hypothesis,comparison,decision}.json`。每个预测运行均由 `src/evaluate.py` 评分。诊断模型没有标准推理轨迹，只有标准等级；歧义案例不作为修改的必要支持。','',
        '本次仍为论文启发的受限调度实现。新增机制：按推理错误归类、阅读此前训练退化假设、要求两个无歧义失败与一个成功对照支持、限制追加说明长度。没有将开发内容提供给优化模型。','',
        '新调用消耗及复用数据分别计量，不把旧调用作为新费用：','',json.dumps(usage,ensure_ascii=False,indent=2),'',
        '训练反复选型及开发集历史开发使用限制了泛化结论；单次预测差异不能证明稳定提升。']
    (out/'report.md').write_text('\n'.join(lines)+'\n')
    core.save(out/'execution-status.json',{'status':'complete','selected_train_run':str(best.relative_to(core.ROOT)),
        'selected_dev_run':str(devbest.relative_to(core.ROOT)),'new_candidates':len(history),
        'selected_version':core.read(best/'config.json')['version'],'report':'report.md'})


def run(out):
    protocol=core.verify(out)
    for line in (core.ROOT/'.env').read_text().splitlines():
        if line.startswith('DEEPSEEK_API_KEY='):
            core.os.environ['DEEPSEEK_API_KEY']=line.split('=',1)[1].strip().strip('\"\'')
    core.DIAG=protocol['role_prompts']['diagnosis'];core.OPT=protocol['role_prompts']['optimizer']
    original_validate=core.validate_addition
    # Bound wrapper keeps the frozen original validator without modifying the original source.
    def check(args,diagnoses,rows):
        original_validate(args,diagnoses,rows)
        if len(args['addition'])>1200:raise ValueError('Addition must be at most 1200 characters')
        supporting=[r for r in diagnoses if r['example_id'] in args['support_ids']]
        if sum(r['case_kind']=='failure' and r['attribution']['gold_ambiguity'] is False for r in supporting)<2 or not any(r['case_kind']=='success' for r in supporting):
            raise ValueError('Need two unambiguous failures and one successful counterexample')
        return args
    core.validate_addition=check;core.diagnose=recovery.diagnose
    calls=core.Calls(out,protocol)
    rows=core.load_jsonl(core.TRAIN)
    groups={r['example_id']:r['scenario_group'] for r in core.load_jsonl(core.MANIFEST)}
    best=BASELINE;history=[];misses=0;priority=[]
    prior=core.read(out/'previous-training-history.json')
    for n in range(1,4):
        rd=out/'rounds'/f'{n:03d}';rd.mkdir(parents=True,exist_ok=True)
        if (rd/'decision.json').exists():decision=core.read(rd/'decision.json')
        else:
            version=core.candidate(out,calls,rd,best,rows,prior+history,priority)
            cand=core.evaluate(out,calls,version,'train-cv',out.name)
            comp=core.compare(best,cand,rows,groups);core.save(rd/'comparison.json',comp)
            accepted,_,_=core.retain(comp['delta_mae'],misses)
            decision={'accepted':accepted,'candidate':str(cand.relative_to(core.ROOT)),
                'parent':str(best.relative_to(core.ROOT)),'best':str((cand if accepted else best).relative_to(core.ROOT)),
                'delta_mae':comp['delta_mae']}
            core.save(rd/'decision.json',decision)
        history.append(decision);best=core.ROOT/decision['best']
        _,misses,stop=core.retain(decision['delta_mae'],misses)
        comp=core.read(rd/'comparison.json');priority=comp['fixed']+comp['broken']
        core.save(out/'best.json',{'path':str(best.relative_to(core.ROOT)),'history':history})
        print('Decision',n,decision,flush=True)
        if stop:break
    frozen={'best':str(best.relative_to(core.ROOT)),'prompt_sha256':core.sha(best/'prompt.txt'),
        'history':history,'time':datetime.now(timezone.utc).isoformat()}
    if (out/'frozen.json').exists():assert core.read(out/'frozen.json')['best']==frozen['best']
    else:core.save(out/'frozen.json',frozen)
    devbest=DEV_BASELINE if best==BASELINE else core.evaluate(out,calls,core.read(best/'config.json')['version'],'dev',out.name)
    core.save(out/'dev-comparison.json',core.compare(DEV_BASELINE,devbest,core.load_jsonl(core.ROOT/'data/raw/dev.jsonl'),groups))
    summarize(out,BASELINE,best,DEV_BASELINE,devbest,history)
    print('COMPLETE',out,flush=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('command',choices=['prepare','run']);ap.add_argument('--experiment-id',required=True)
    args=ap.parse_args()
    if not re.fullmatch('[A-Za-z0-9_-]+',args.experiment_id):ap.error('Invalid experiment id')
    out=core.ROOT/'results/analysis/task1-react-optimization'/args.experiment_id
    if args.command=='prepare':prepare(out)
    else:run(out)

if __name__=='__main__':main()
