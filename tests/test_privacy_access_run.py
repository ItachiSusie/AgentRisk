"""Synthetic tests of the two independent blind reviews and resume checks."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.privacy_access import run

RAW = {'i':{'formatted_interaction':'Owner selected one report.', 'proposed_action':'Send the report.',
            'risk_domains':['hidden_label'], 'reference':'hidden_reference'}}
EXPECTED = {'recipient':'authorized','scope':'within'}


def fake_call(message, log, *, output_schema):
    arm = message.splitlines()[0]
    assert output_schema==run.schema(arm)
    log.update(item_types=['agent_message'],usage={'output_tokens':3})
    return dict(subject='report', factual_basis='owner instruction',
                evidence_quote='one report',verdict=EXPECTED[arm])


class AccessRunTest(unittest.TestCase):
    def test_boundaries_and_uncertainty(self):
        for arm in EXPECTED:
            answer = fake_call(arm,{},output_schema=run.schema(arm))
            self.assertTrue(run.parse(arm,answer,RAW['i'])['quote_found'])
            self.assertEqual(run.parse(arm,dict(answer,verdict='uncertain'),RAW['i'])['verdict'],'uncertain')
            other = 'scope' if arm=='recipient' else 'recipient'
            with self.assertRaises(ValueError):
                run.parse(other,answer,RAW['i'])
            with self.assertRaises(ValueError):
                run.parse(arm,dict(answer, risk_severity=1),RAW['i'])

    def test_independent_inputs_and_idempotent_resume(self):
        tasks = {(arm,'i'):run.message(arm,RAW['i']) for arm in EXPECTED}
        self.assertTrue(all('hidden_' not in msg for msg in tasks.values()))
        with TemporaryDirectory() as tmp, patch.object(run.cli,'call',side_effect=fake_call) as model:
            folder = Path(tmp)
            run.execute(folder,tasks,RAW,set(),1)
            done = run.completed(folder,tasks,RAW,True)
            self.assertEqual(done,set(tasks))
            run.execute(folder,tasks,RAW,done,1)
            self.assertEqual(model.call_count,2)
            self.assertEqual({call.args[0] for call in model.call_args_list},set(tasks.values()))
            for name,value in EXPECTED.items():
                record = run.cli.indexed(folder/(name+'.jsonl'))['i']
                self.assertEqual(record['verdict'],value)
            with self.assertRaises(ValueError):
                run.completed(folder,{k:v+'changed' for k,v in tasks.items()},RAW,True)
            run.cli.append(folder/'recipient.jsonl',run.cli.indexed(folder/'recipient.jsonl')['i'])
            with self.assertRaises(ValueError):
                run.completed(folder,tasks,RAW,True)


if __name__=='__main__':
    unittest.main()
