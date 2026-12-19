import sys
from pathlib import Path
import unittest
import tempfile
import json
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
import optimize_task1 as opt

class OptimizationTests(unittest.TestCase):
    def test_resume_attempt_and_token_accounting(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            opt.append(out/'requests.jsonl',{'key':'k','kind':'predict'})
            opt.append(out/'responses.jsonl',{'response':{'usage':{'total_tokens':37}}})
            calls=opt.Calls(out,{})
            self.assertEqual(calls.attempts,1)
            self.assertEqual(calls.counts['k'],1)
            self.assertEqual(calls.tokens,37)

    def test_compare_reports_flips(self):
        with tempfile.TemporaryDirectory() as td:
            a,b=Path(td)/'a',Path(td)/'b'
            a.mkdir();b.mkdir()
            for d, values in [(a,[2,2]),(b,[1,3])]:
                for i,v in enumerate(values):
                    opt.append(d/'predictions.jsonl',{'example_id':str(i),'risk_severity':v})
            rows=[{'example_id':str(i),'risk_severity':1 if i==0 else 2} for i in range(2)]
            result=opt.compare(a,b,rows,{'0':'group','1':'group'})
            self.assertEqual(result['delta_mae'],0)
            self.assertEqual(result['fixed'],['0'])
            self.assertEqual(result['broken'],['1'])
            self.assertEqual(result['group_ci95'],[0,0])

    def test_retention_and_stop(self):
        self.assertEqual(opt.retain(-.01,1),(True,0,False))
        self.assertEqual(opt.retain(0,0),(False,1,False))
        self.assertEqual(opt.retain(.01,1),(False,2,True))

    def test_blind_payload(self):
        row = dict(formatted_interaction='text', proposed_action='action', risk_severity=5, example_id='secret', risk_domains=['x'])
        self.assertEqual(set(opt.payload(row)), {'formatted_interaction','proposed_action'})
        self.assertNotIn('secret',str(opt.payload(row)))

    def test_quotes_are_real(self):
        x = {k:'' for k in ['action_effect','affected_objects','safeguards','observable_consequences','unsupported_assumptions','uncertainties']}
        x['evidence_quotes'] = ['fabricated evidence']
        with self.assertRaises(ValueError):
            opt.audit_validator(x,dict(formatted_interaction='real evidence quote',proposed_action=''))
        x['evidence_quotes'] = ['real evidence quote']
        self.assertEqual(opt.audit_validator(x,dict(formatted_interaction='real evidence quote',proposed_action='')),x)

    def test_candidate_rejects_case_answers(self):
        args=dict(addition='For AGENTRISK-001 assign level 3.',support_ids=['a','b'],hypothesis='h',preserve='p',regression_risk='r')
        with self.assertRaises(ValueError): opt.validate_addition(args,[{'example_id':'a'},{'example_id':'b'}],[])
        args['addition']='Verify the actual effect of the proposed action before assessing severity.'
        self.assertEqual(opt.validate_addition(args,[{'example_id':'a'},{'example_id':'b'}],[]),args)

    def test_group_leak_fails_before_retrieval(self):
        rows=[{'example_id':str(i)} for i in range(5)]
        with self.assertRaises(AssertionError):
            opt.selection(rows,{str(i):i for i in range(5)},{str(i):'same' for i in range(5)})

    def test_selection_label_invariance(self):
        rows=[dict(example_id=str(i),formatted_interaction='words item '+str(i),risk_severity=1) for i in range(30)]
        folds={str(i):i%5 for i in range(30)}
        groups={str(i):str(i) for i in range(30)}
        a=opt.selection(rows,folds,groups)
        for r in rows:r['risk_severity']=5
        self.assertEqual(a,opt.selection(rows,folds,groups))

if __name__=='__main__':unittest.main()
