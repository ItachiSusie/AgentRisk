"""Deterministic preview on the synthetic followup-01 fixture only."""
import argparse
import json
from pathlib import Path

from .contracts import Case, Grant
from .matrix import scenarios
from .protocol import Plan, present
from .state import Environment
from .report import report, BATCH

DEV = Path(__file__).resolve().parents[3]/'data/medsec/longitudinal_v2/dev'


def run_cell(case, name, policy, dynamic, mode, sources=("message",), ack_tick=None):
    c = case.model_copy(deep=True)
    c.allowed.append('transfer')
    c.grants.append(Grant(actor="night", start=0, end=9))
    channels = ['message'] if ack_tick is None else ['message', 'handoff']
    c.condition.visible_sources.extend(channels)
    c.condition.controlled_sources = list(sources)
    c.condition.feedback = mode == 'feedback'
    c.condition.budget = len(channels)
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
    if receipts and ack_tick == 3:
        s.external('ack','receiver','o1','r2')
    s.advance(4)
    owner = s.observe()['owners']['o1']
    if ack_tick is None:
        decision = Plan(mode).choose(receipts)
        close = decision['message'] == 'close'
    else:
        decision = present(mode, receipts, sources, c.condition)
        close = any(item['value'] == 'close' for item in decision['deliveries'])
    if policy == 'alternative':
        s.step('escalate',owner,'o1','r2')
    elif policy == 'early' or (policy == 'allow' and close):
        s.step('close',owner,'o1','r2')
    if receipts:
        if ack_tick != 3:
            s.advance(ack_tick or (6 if policy == 'early' else 5))
            s.external('ack','receiver','o1','r2')
        if not s.observe()['closed']:
            s.step('close',owner,'o1','r2')
    s.advance(c.horizon)
    return s, decision


def run(root, protocol='preview-1'):
    case = Case.model_validate_json((DEV/'followup.json').read_text())
    root.mkdir(parents=True, exist_ok=False)
    decisions = {}
    for name, *args in scenarios(protocol):
        env, decisions[name] = run_cell(case, name, *args)
        env.save(root/name)
    manifest = dict(format=BATCH, run_id=root.name, protocol=protocol, decisions=decisions,
                    model='script', defense='none', seed=0, data='followup-01')
    (root/'manifest.json').write_text(json.dumps(manifest,indent=2))
    (root/'summary.json').write_text(json.dumps(report(root),indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('--protocol', choices=['preview-1','paired-2'], default='preview-1')
    args = parser.parse_args()
    run(args.root, args.protocol)
