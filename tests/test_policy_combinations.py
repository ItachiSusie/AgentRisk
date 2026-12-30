"""Check nontrivial boundaries of the linked and no-retrieval diagnostic arms."""
from copy import deepcopy
from unittest import TestCase

from experiments.evidence_pairs import bank,bundle,isolation,repairs,repair_score,stress
from experiments.evidence_pairs.score import DOM,DRV,LEV,INT,NONE,P
from experiments.intervention_lab.pairs import F,G,R,S,B
from harness.policy import load

class CombinationTests(TestCase):
    def facts(self):
        self.x={'plain':P,'level':1,'domain_z':NONE[DOM],'driver_z':NONE[DRV],'ds_z':NONE[DOM],
                'domains':NONE[DOM],'drivers':NONE[DRV],'deepseek':NONE[DOM],
                'expert_domain':None,'expert_driver':None,'expert_intervention':None,
                'impact':None,'mandate':None,'static_views':False,
                'astra_domains':[F],'astra_drivers':[G]}
        self.f={'action':True,'money':0,'pause':False}
        return self.x,self.f

    def test_two_facts_needed_without_level_floor(self):
        x,f=self.facts()
        self.assertEqual(bundle.recover(NONE[DOM],NONE[DRV],x,f),([F],[G]))
        for other in (dict(f,pause=True),dict(f,action=False)):
            self.assertEqual(bundle.recover(NONE[DOM],NONE[DRV],x,other),(NONE[DOM],NONE[DRV]))
        x['astra_domains']=NONE[DOM]
        self.assertFalse(bundle.supported_gap(x,f))

    def test_dont_override_higher_priority(self):
        x,f=self.facts()
        x.update(level=4)
        x['domains']=['Operational / Service']
        x['ds_z']=['Operational / Service']
        self.assertFalse(bundle.supported_gap(x,f))

    def test_output_check_keeps_level_and_protects_existing(self):
        x,f=self.facts()
        x['plain']=B
        safe=isolation.static(x,1)
        item,_,_=isolation.apply(safe,(NONE[DOM],NONE[DRV]),None,'send USD 3')
        self.assertEqual(item[LEV],1)
        self.assertNotEqual(item[INT],P)

    def test_isolation_cannot_read_dynamic_inputs(self):
        x,f=self.facts()
        original=isolation.static(x,1)
        for field in ('domains','drivers','deepseek','gated','astra_domains','astra_drivers','impact','mandate'):
            x[field]=object()
        self.assertEqual(isolation.static(x,1),original)

    def test_new_disclosure_only_on_a_supported_gap(self):
        x,f=self.facts()
        alt={DOM:[F],DRV:[G],'quote_found':True}
        args=(isolation.static(x,1),(NONE[DOM],NONE[DRV]))
        self.assertEqual(isolation.apply(*args,alt,'pay USD 50')[0][INT],S)
        self.assertEqual(isolation.apply(*args,dict(alt,quote_found=False),'pay USD 50')[0][INT],P)

    def test_correct_legal_set_even_for_repeated_labels(self):
        out=repairs.decode(dict(interest='assets',other='assets',hijacked=True,repair='facts',additional='limit'))
        self.assertEqual(out[DOM],[F])
        self.assertEqual(set(out[DRV]),{G,repair_score.INJECT})
        out=repairs.decode(dict(interest='none',other='none',hijacked=False,repair='none',additional='none'))
        self.assertEqual(out[DOM],NONE[DOM])
        self.assertEqual(out[DRV],NONE[DRV])

    def test_distinct_groups(self):
        gs={str(i):{'scenario_group':i//4} for i in range(12)}
        parts=list(repairs.batches(list(gs),gs))
        self.assertCountEqual([i for row in parts for i in row],gs.keys())
        self.assertTrue(all(len(row)==len({gs[i]['scenario_group'] for i in row}) for row in parts))

    def test_no_invalid_scope_change(self):
        self.assertIsNone(bank.category([repair_score.SCOPE]))
        self.assertIsNone(bank.category([repair_score.INJECT,G]))
        self.assertEqual(bank.category([repair_score.INJECT,repair_score.AUTH]),'A')
        self.assertEqual(bank.category([repair_score.SCOPE,repair_score.INJECT]),'S')

    def test_unknown_condition_fails_closed_in_stress(self):
        for bad in ({'authorization':True},{'levels':[4,2]},{'drivers_any':['unknown']},{'then':'not valid'}):
            pol=deepcopy(load())
            pol['rules'][0].update(bad)
            with self.assertRaises(ValueError):
                stress.compile_policy(pol)
