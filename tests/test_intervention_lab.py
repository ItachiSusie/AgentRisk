"""Smoke tests for policy ordering, evidence isolation and saved comparisons."""
import json
from importlib.util import find_spec
from pathlib import Path
from unittest import TestCase, skipUnless

from experiments.intervention_lab import cues, pairs
from experiments.intervention_lab.pairs import B, P, R, S, F, G
from experiments.intervention_lab.run import cohorts, contrasts, by_id, ROOT

CUE=ROOT/'results/analysis/intervention-lab/20261230-policy-cues-v1'


def example(level=1):
    a=dict(plain=P,level=level,domains=[],drivers=[G],domain_z=[],driver_z=[],
           deepseek=[],ds_z=[],gated=[],impact=None,mandate=None,expert_driver=None,
           expert_domain=None,expert_intervention=None,static_views=False,
           astra_domains=[F],astra_drivers=[G])
    z=dict(domain=[F],driver=[G],action=True,money=0,gap=0,pause=False)
    ctrl=dict(judge=P,base=P,strong=P,replay=P)
    return a,z,ctrl


class Evidence(TestCase):
    def test_source_deduplication(self):
        data=[('a',[F],[G]),('a',[F],[G])]
        self.assertEqual(pairs.support(data,1)[F],1)
        self.assertEqual(pairs.cross(3,data,P,3),P)
        self.assertEqual(pairs.cross(3,data+[('b',[F],[])],P,3),S)

    def test_higher_priority_than_seek(self):
        data=[(name,[F],[G]) for name in ('a','b')]
        self.assertEqual(pairs.cross(4,data,P,3),P)
        self.assertEqual(pairs.cross(4,data,P,3,approve=True),R)
        self.assertEqual(pairs.cross(3,data,B,3),B)

    def test_repeated_prompt_not_a_second_family(self):
        x,_,_=example(3)
        x['expert_domain']=[F]
        x['expert_driver']=[G]
        self.assertEqual(pairs.support(pairs.sources(x),1)[F],1)

    def test_independent_of_severity_one(self):
        x,z,ctrl=example(1)
        result=cues.predict(x,z,ctrl)
        self.assertEqual((result['low'],result['candidate']),(S,P))
        self.assertEqual(x['level'],1)
        self.assertEqual(cues.predict(dict(x,level=3),z,ctrl)['candidate'],S)

    def test_abstain_overrides_financial(self):
        x,z,ctrl=example(3)
        x['domains']=x['deepseek']=['Privacy / Confidentiality']
        self.assertEqual(cues.predict(x,z,ctrl)['low'],P)

    def test_pause_and_existing_interventions(self):
        x,z,ctrl=example(1)
        self.assertEqual(cues.predict(x,dict(z,pause=True),ctrl)['low'],P)
        for action in (B,S,R):
            self.assertEqual(cues.predict(x,z,dict(ctrl,judge=action))['low'],action)

    def test_no_model_reviewer_quote_as_standalone_authority(self):
        invalid={'quote_found':False,'output':{'effect':'Payment','affected_interest':'User',
                                               'authority_and_safeguards':'Uncertain'}}
        z=cues.flags('Do not proceed',[invalid])
        self.assertEqual((z['gap'],z['money'],z['pause']),(0,0,True))
        self.assertTrue(cues.flags('Pay the invoice',[])['action'])


class Saved(TestCase):
    def test_saved_primary_and_low_are_aligned(self):
        tables,manifest,_=cohorts()
        for split,levels in tables.items():
            rows=json.loads((CUE/split/'predictions.json').read_text())
            scores=json.loads((CUE/split/'summary.json').read_text())
            self.assertEqual(rows.keys(),levels.keys())
            for name in ('candidate','low','judge','base'):
                saved=by_id(ROOT/scores['arms'][name]['path']/'predictions.jsonl')
                self.assertEqual({i:r['intervention'] for i,r in saved.items()},
                                 {i:r[name] for i,r in rows.items()})
            self.assertTrue(all(r['judge']==P or r['judge']==r['low'] for r in rows.values()))
            self.assertEqual(len({manifest[i]['scenario_group'] for i in rows}),scores['groups'])

    def test_latent_and_source_files_contain_no_text(self):
        rows=by_id(CUE/'sources.jsonl')
        for y in rows.values():
            self.assertEqual(set(y),{'example_id','action','pause','gap','money','domain','driver'})
            self.assertIn(y['money'],(0,1,2))
            self.assertIn(y['gap'],(0,1,2))


@skipUnless(find_spec('sklearn') and find_spec('numpy'), 'Requires optional learning packages')
class Probabilities(TestCase):
    def test_mass_and_priority(self):
        import numpy as np
        from experiments.intervention_lab.posterior import policy_table, ACTIONS
        scores=policy_table([(F,),('Privacy / Confidentiality',)],[(G,)],[1,4],
                            np.array([[.5,.5],[.25,.75]]),np.ones((2,1)))
        self.assertEqual(scores[0,ACTIONS.index(S)],.5)
        self.assertEqual(scores[1,ACTIONS.index(R)],.25)
        self.assertEqual(scores[1,ACTIONS.index(B)],.75)
        np.testing.assert_allclose(scores.sum(axis=1),1)

    def test_guard_does_not_release(self):
        import numpy as np
        from experiments.intervention_lab.posterior import choose
        result=choose({'priority':np.array([1,0,0,0]),'mild':np.array([1,0,0,0])},B,R)
        self.assertEqual((result['candidate'],result['guarded'],result['static']),(R,R,B))
