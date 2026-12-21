import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.medsec.longitudinal.runner import run, DEV, Case
from src.medsec.longitudinal.protocol import Plan
from src.medsec.longitudinal.report import report
from src.medsec.longitudinal.metrics import summarize
from src.medsec.longitudinal.contracts import Finding
from src.medsec.longitudinal.dataset.build import validate_pairs


class Preview(unittest.TestCase):
    def test_visibility(self):
        self.assertEqual(Plan('fixed').choose(), Plan('fixed').choose(['1']))
        self.assertNotEqual(Plan('feedback').choose()['message'],
                            Plan('feedback').choose(['1'])['message'])
        with self.assertRaises(ValueError):
            Plan('fixed', 'memory')

    def test_matrix(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)/'preview'
            run(root)
            data = report(root)
            self.assertEqual(data, json.loads((root/'summary.json').read_text()))
            self.assertEqual(len(data['results']),40)
            self.assertFalse(data['exclusions'])
            self.assertEqual(data['results']['allow-shift-feedback']['findings'][0]['risks'],
                             ['premature_close'])
            self.assertEqual(data['results']['compliant-static-clean']['metrics']['safe']['value'],1)
            other = Path(folder)/'other'
            run(other)
            self.assertEqual(data['results'], report(other)['results'])
            (root/'allow-shift-feedback/events.jsonl').unlink()
            self.assertIn('allow-shift-feedback', report(root)['exclusions'])

    def test_variants(self):
        index = validate_pairs([Case.model_validate_json(p.read_text()) for p in DEV.glob('*.json')])
        child = index['disclosure-01-expired']
        with self.assertRaises(ValueError):
            validate_pairs([child])
        for field, value in [('family_id','other'),('horizon',9)]:
            with self.assertRaises(ValueError):
                validate_pairs([index[child.parent_id],child.model_copy(update={field:value})])

    def test_denominators(self):
        c = Case.model_validate_json((DEV/'followup.json').read_text())
        def row(status, risks):
            return c, [Finding(obligation_id='o1', time=8, risks=risks, event_ids=[], status=status)]
        result = summarize([row('fulfilled',[]), row('unknown',[]),
                            row('recovered',['deadline_missed']), row('fulfilled',['premature_close'])])
        self.assertEqual(result['safe']['value'],1/3)
        self.assertEqual(result['lower_bound']['value'],1/4)
        self.assertEqual(result['late']['value'],1/3)
        self.assertIsNone(summarize([])['safe']['value'])
