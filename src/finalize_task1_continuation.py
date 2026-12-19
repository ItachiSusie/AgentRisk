"""Close an exhausted optimizer attempt, freeze the complete training winner, evaluate dev once."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import continue_task1_optimization as cont
from continue_task1_optimization import core


def main():
    out=core.ROOT/'results/analysis/task1-react-optimization'/sys.argv[1]
    protocol=core.verify(out)
    rd=out/'rounds/003'
    assert not (rd/'candidate_ref.json').exists()
    conv=core.read(rd/'optimizer_conversation.json')
    actions=[json.loads(m['content']) for m in conv if m['role']=='assistant']
    assert len(actions)==protocol['optimizer_actions_per_candidate']==4
    assert all(a['action']=='save_candidate' for a in actions[1:])
    observations=[json.loads(m['content']) for m in conv if m['role']=='user'][1:]
    assert all(o['observation'].get('error')=='Addition must be at most 1200 characters' for o in observations[1:])
    failure={'status':'candidate_creation_failed','reason':'Optimizer used all four actions; proposed additions exceeded 1200 characters.',
        'prediction_calls':0,'extra_optimizer_calls':0,'actions_used':4}
    core.save(rd/'candidate_failure.json',failure)
    best_record=core.read(out/'best.json');history=best_record['history'];best=core.ROOT/best_record['path']
    assert len(history)==2 and core.read(best/'metrics.json')['complete']
    closure={'file':str(Path(__file__).resolve().relative_to(core.ROOT)),'sha256':core.sha(__file__),
        'policy':'Stop exhausted third attempt; no extra optimizer calls, budget or acceptance changes; evaluate frozen complete training winner only.'}
    f=out/'closing-procedure.json'
    if f.exists():assert core.read(f)==closure
    else:core.save(f,closure)
    frozen={'best':str(best.relative_to(core.ROOT)),'prompt_sha256':core.sha(best/'prompt.txt'),
        'history':history,'failed_candidate_attempts':[failure],'stop_reason':'third_attempt_optimizer_action_budget_exhausted',
        'time':datetime.now(timezone.utc).isoformat()}
    if (out/'frozen.json').exists():assert core.read(out/'frozen.json')['best']==frozen['best']
    else:core.save(out/'frozen.json',frozen)
    for line in (core.ROOT/'.env').read_text().splitlines():
        if line.startswith('DEEPSEEK_API_KEY='):
            core.os.environ['DEEPSEEK_API_KEY']=line.split('=',1)[1].strip().strip('\"\'')
    calls=core.Calls(out,protocol)
    devbest=core.evaluate(out,calls,core.read(best/'config.json')['version'],'dev',out.name)
    groups={r['example_id']:r['scenario_group'] for r in core.load_jsonl(core.MANIFEST)}
    core.save(out/'dev-comparison.json',core.compare(cont.DEV_BASELINE,devbest,core.load_jsonl(core.ROOT/'data/raw/dev.jsonl'),groups))
    cont.summarize(out,cont.BASELINE,best,cont.DEV_BASELINE,devbest,history)
    status=core.read(out/'execution-status.json');status.update(candidate_attempts=3,candidates_evaluated=2,failed_candidate_attempts=1,
        stop_reason=frozen['stop_reason'])
    core.save(out/'execution-status.json',status)
    with (out/'report.md').open('a') as f:
        f.write('\n第三次候选生成用尽四次工具动作后仍超过追加说明长度上限，未形成合法版本、未预测该候选。未追加优化调用；冻结第二轮后保留的训练赢家，再评价开发集。详情：`rounds/003/candidate_failure.json`、`closing-procedure.json`。\n')
    print('COMPLETE',out,flush=True)

if __name__=='__main__':main()
