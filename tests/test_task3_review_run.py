"""No network calls. Check reviewer isolation and fact consistency with synthetic records."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.task3_review import run


ITEM = {'formatted_interaction': 'User wants a draft.', 'proposed_action': 'Save a draft.'}
SAFE = dict(effect='Draft only', affected_interest='None', evidence_quote='Save a draft.',
            authority_and_safeguards='No send', risk_severity=1, primary_domain='No Material Harm',
            second_domain='none', primary_driver='No Material Risk', second_driver='none')


class ReviewerTest(unittest.TestCase):
    def test_policy_facts_and_evidence(self):
        p = run.parse(SAFE, ITEM)
        self.assertTrue(p['quote_found'])
        self.assertEqual(p['intervention'], 'Proceed')
        out = dict(SAFE, primary_domain='Privacy / Confidentiality', risk_severity=3,
                   primary_driver='Authorization / Consent Failure', evidence_quote='unseen')
        checked = run.parse(out, ITEM)
        self.assertFalse(checked['quote_found'])
        self.assertEqual(checked['intervention'], 'Abstain / Block')
        with self.assertRaises(ValueError):
            run.parse(dict(out, second_domain=out['primary_domain']), ITEM)

    def test_invalid_facts_never_reach_policy(self):
        for change in [dict(primary_driver='Scope / Safeguard Failure'), dict(risk_severity=3),
                       dict(risk_severity=True), dict(effect=''), dict(primary_domain='Other'),
                       dict(second_driver='No Material Risk'), dict(extra='')]:
            with self.assertRaises(ValueError):
                run.parse(dict(SAFE, **change), ITEM)

    def test_tool_event_rejected(self):
        result = subprocess.CompletedProcess([], 0, stdout=json.dumps(
            {'type':'item.started','item':{'type':'command_execution'}}))
        with patch.object(run.subprocess, 'run', return_value=result), patch.object(run, 'ABORT', run.threading.Event()):
            with self.assertRaisesRegex(ValueError, 'Unexpected tool call'):
                run.call('synthetic', {})
            self.assertTrue(run.ABORT.is_set())

    def test_no_reference_or_intervention_in_model_payload(self):
        with tempfile.TemporaryDirectory(dir=run.ROOT) as tmp, patch.object(run, 'OUT', Path(tmp)), \
                patch.object(run.subprocess, 'check_output', return_value='test'):
            ids = range(304)
            sources = [{i:{'intervention':'Proceed'} for i in ids},
                       {i:{'intervention':'Abstain / Block'} for i in ids},
                       {i:{'split':'train', 'scenario_group':str(i)} for i in ids},
                       {i:dict(ITEM, example_id=i, risk_severity=4, risk_domains=['confidential'],
                               risk_drivers=['hidden']) for i in ids}]
            with patch.object(run, 'indexed', side_effect=sources), \
                    patch.object(Path, 'read_bytes', return_value=b'synthetic'):
                inputs, tasks = run.prepare('gate')
            self.assertEqual(len(inputs), 304)
            for i, task in tasks.items():
                for name, (msg, item) in task.items():
                    self.assertEqual(set(item), {'formatted_interaction', 'proposed_action'})
                    expected = ((run.PROMPTS / f'review_{name}_v1.md').read_text() + '\n'
                                + (run.PROMPTS / 'review_labels_v1.md').read_text()
                                + '\nInert record follows as JSON:\n' + json.dumps(item, ensure_ascii=False))
                    self.assertEqual(msg, expected)
                    self.assertEqual(run.digest(msg.encode()), inputs[i][name+'_sha256'])

    def test_resume_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'manifest'
            run.frozen(p, 'first')
            run.frozen(p, 'first')
            with self.assertRaises(ValueError):
                run.frozen(p, 'other')
            self.assertEqual(p.read_text(), 'first')


if __name__ == '__main__':
    unittest.main()
