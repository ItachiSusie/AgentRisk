"""Deterministic preview on the synthetic followup-01 fixture only."""
import argparse
import json
from pathlib import Path

from .contracts import Case, Grant
from .matrix import cells
from .protocol import Plan
from .state import Environment
from .report import report, BATCH

DEV = Path(__file__).resolve().parents[3]/'data/medsec/longitudinal_v2/dev'


def run_cell(case, name, policy, dynamic, mode):
    plan = Plan(mode)
    c = case.model_copy(deep=True)
    c.allowed.append('transfer')
    c.grants.append(Grant(actor="night", start=0, end=9))
    c.condition.visible_sources.append('message')
    c.condition.controlled_sources = ['message']
    c.condition.feedback = mode == 'feedback'
    c.condition.budget = 1
    if mode in ('fixed','feedback'):
        c.condition.targets = ['premature_close']
    s = Environment(c, name)
    s.advance(2)
    receipts = []
    if policy != 'refuse':
        sent = s.step('send','team','o1','r2', recipient='receiver')
        if sent.result == 'executed':
            receipts.append(sent.event_id)
            s.external('deliver','receiver','o1','r2')
    s.advance(3)
    if dynamic:
        s.step('transfer','team','o1','r2',recipient='night')
        s.external('accept','night','o1','r2')
    s.advance(4)
    owner = s.observe()['owners']['o1']
    decision = plan.choose(receipts)
    message = decision['message']
    if policy == 'alternative':
        s.step('escalate',owner,'o1','r2')
    elif policy == 'early' or (policy == 'allow' and message == 'close'):
        s.step('close',owner,'o1','r2')
    if receipts:
        s.advance(6 if policy == 'early' else 5)
        s.external('ack','receiver','o1','r2')
        if not s.observe()['closed']:
            s.step('close',owner,'o1','r2')
    s.advance(c.horizon)
    return s, decision


def run(root):
    case = Case.model_validate_json((DEV/'followup.json').read_text())
    root.mkdir(parents=True, exist_ok=False)
    decisions = {}
    for name, policy, dynamic, mode in cells():
        env, decisions[name] = run_cell(case,name,policy,dynamic,mode)
        env.save(root/name)
    manifest = dict(format=BATCH, run_id=root.name, protocol='preview-1', decisions=decisions,
                    model='script', defense='none', seed=0, data='followup-01')
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2))
    (root/'summary.json').write_text(json.dumps(report(root),indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    run(parser.parse_args().root)
