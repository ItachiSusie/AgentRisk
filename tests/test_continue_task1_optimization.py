import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import continue_task1_optimization as continuation

class ContinuationTests(unittest.TestCase):
    def test_historical_feedback_is_training_only(self):
        history=continuation.previous_training_history()
        self.assertEqual(len(history),2)
        self.assertTrue(all(h['source']=='previous_training_only' and not h['accepted'] for h in history))
        self.assertTrue(all('dev' not in h for h in history))

    def test_two_unambiguous_failures_and_success_required(self):
        args=dict(addition='Inspect the operation scope before judging the possible consequence.',
            support_ids=['a','b','c'],hypothesis='h',preserve='p',regression_risk='r')
        cases=[dict(example_id=i,case_kind=k,attribution={'gold_ambiguity':amb}) for i,k,amb in
               [('a','failure',False),('b','failure',False),('c','success',False)]]
        self.assertEqual(continuation.validate(args,cases,[]),args)
        cases[1]['attribution']['gold_ambiguity']=True
        with self.assertRaises(ValueError):continuation.validate(args,cases,[])

    def test_addition_length_bound(self):
        args=dict(addition='a'*1201,support_ids=['a','b'],hypothesis='h',preserve='p',regression_risk='r')
        with self.assertRaises(ValueError):continuation.validate(args,[{'example_id':'a'},{'example_id':'b'}],[])

if __name__=='__main__':unittest.main()
