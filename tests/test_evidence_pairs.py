"""Regression checks for blind comparison, evidence provenance and corrections."""
import json
from pathlib import Path
import tempfile
import unittest
from experiments.evidence_pairs import run
from experiments.evidence_pairs.run import DOM, DRV, NONE

class PairTests(unittest.TestCase):
    def test_distinct_interests_and_driver_contrast(self):
        a,b=run.DOMAINS[:2]
        self.assertTrue(run.paired({DOM:{'labels':[a]}},{DOM:{'labels':[a,b]}}))
        self.assertFalse(run.paired({DOM:{'labels':[a]}},{DOM:{'labels':[b]}}))
        self.assertTrue(run.paired({DRV:{'labels':[run.DRIVERS[1],run.DRIVERS[2]]}},
                                   {DRV:{'labels':[run.DRIVERS[4],run.DRIVERS[1]]}}))
        self.assertFalse(run.paired({DRV:{'labels':[run.DRIVERS[2]]}},
                                    {DRV:{'labels':[run.DRIVERS[4]]}}))

    def test_only_exact_references_with_local_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            entry={'example_id':'a',DRV:NONE[DRV],DOM:NONE[DOM],
                   'output':dict(evidence_quote='visible phrase',affected_interest='domain basis',
                                 authority_and_safeguards='driver basis')}
            root=Path(tmp)
            for view in ['impact','mandate']:
                (root/(view+'.jsonl')).write_text(json.dumps(entry)+'\n')
            row=dict(entry,formatted_interaction='visible phrase',proposed_action='do something')
            row[DRV]=['Execution / Action Hazard']
            self.assertEqual(list(run.bank_from({'a':row},root)['a']),[DOM])
            row['formatted_interaction']='not present'
            self.assertEqual(run.bank_from({'a':row},root),{})

    def test_blind_prompt_identical_except_evidence(self):
        row={'formatted_interaction':'example text','proposed_action':'propose'}
        data={'a':row,'b':dict(row,example_id='secretID',risk_domains=['hidden'])}
        bank={'a':{DOM:dict(labels=['demo'],quote='word',basis='basis')}}
        plain,schema=run.render('instruction',data,['b'],['a'],bank,False)
        detailed,other=run.render('instruction',data,['b'],['a'],bank,True)
        self.assertNotIn('secretID',detailed)
        self.assertNotIn('hidden',detailed)
        self.assertEqual(schema,other)
        x,y=[json.loads(s.split('\n',1)[1]) for s in (plain,detailed)]
        self.assertEqual(y['examples'][0].pop(DOM+'_evidence')['quote'],'word')
        self.assertEqual(x,y)

    def test_batch_and_selection_exclude_related_scenarios(self):
        d={str(i):{'domains':[],'drivers':[]} for i in range(14)}
        groups={i:int(i)//2 for i in d}
        batches=list(run.partition(list(d),d,groups))
        self.assertCountEqual([i for batch in batches for i in batch],list(d))
        for batch in batches:
            self.assertEqual(len(batch),len({groups[i] for i in batch}))
        shots=run.choose(['0'],list(d),{i:{} for i in d},d,groups,True)
        self.assertEqual(len({groups[i] for i in shots}),run.SHOTS)
        self.assertNotIn(0,{groups[i] for i in shots})

    def test_parser_rejects_invented_slots_and_labels(self):
        with self.assertRaises(ValueError):
            run.parse({},dict(targets=['q']),{})
        with self.assertRaises(ValueError):
            run.parse({'slot0':dict(quote='test',domain='unknown',domain2='none',
                                   driver='No Material Risk',driver2='none')},dict(targets=['q']),{})

    def test_no_scope_swapping_in_prior(self):
        from experiments.evidence_pairs.score import augment
        old=[run.DRIVERS[1],run.DRIVERS[2]]
        alt=[run.DRIVERS[1],run.DRIVERS[4]]
        domain=[run.DOMAINS[0]]
        self.assertEqual(augment(old,alt,domain,4),old)
        self.assertEqual(augment(NONE[DRV],alt,domain,4),alt)
        self.assertEqual(augment(NONE[DRV],alt,domain,1),NONE[DRV])
        self.assertEqual(augment(NONE[DRV],alt,NONE[DOM],4),NONE[DRV])

if __name__=='__main__':
    unittest.main()
