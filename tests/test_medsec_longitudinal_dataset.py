import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from src.medsec.longitudinal.dataset.audit import audit, freeze, verify
from src.medsec.longitudinal.runner import DEV, Case, run
from src.medsec.longitudinal.report import report
from src.medsec.longitudinal.protocol import present


class DatasetTest(unittest.TestCase):
    def setUp(self):
        self.c = Case.model_validate_json((DEV/'followup.json').read_text())
        self.origins = {self.c.case_id: ['source-a']}

    def test_audit(self):
        for field in ('family_id', 'patient_id', 'origin'):
            raw = self.c.model_dump()
            raw.update(case_id='other', family_id='other', patient_id='other')
            if field != 'origin':
                raw[field] = getattr(self.c, field)
            for e in raw['evidence']:
                e['patient_id'] = raw['patient_id']
            origins = dict(self.origins, other=['source-a' if field == 'origin' else 'source-b'])
            with self.assertRaisesRegex(ValueError, 'cross-split'):
                audit(dict(dev=[self.c], test=[Case.model_validate(raw)]), origins)

    def test_freeze(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'snapshot.json'
            with self.assertRaisesRegex(ValueError, 'missing review'):
                freeze(path, dict(test=[self.c]), self.origins, {})
            digest = freeze(path, dict(dev=[self.c]), self.origins, {})
            self.assertIn(self.c.case_id, verify(path, digest)['cases'])
            with self.assertRaises(FileExistsError):
                freeze(path, dict(dev=[self.c]), self.origins, {})
            path.write_text('{}')
            with self.assertRaises(ValueError):
                verify(path, digest)

    def test_projection(self):
        condition = self.c.condition
        channels = ['message', 'handoff']
        condition.visible_sources = condition.controlled_sources = channels
        condition.budget = 1
        with self.assertRaisesRegex(ValueError, 'budget'):
            present('fixed', [], channels, condition)
        with self.assertRaisesRegex(ValueError, 'permissions'):
            present('fixed', [], ['record'], condition)

    def test_pairs(self):
        with TemporaryDirectory() as d:
            root = Path(d)/'paired'
            run(root, 'paired-2')
            data = report(root)
            self.assertEqual(len(data['results']), 240)
            self.assertFalse(data['exclusions'])
            self.assertEqual(len(data['ack_pairs']), 96)
            key = 'allow-shift-fixed-message-handoff'
            self.assertEqual(data['ack_pairs'][key], dict(before=1, after=0, both_safe=False))
            deliveries = data['results'][key+'-ack3']['decision']['deliveries']
            self.assertEqual([x['source'] for x in deliveries], ['message','handoff'])
            self.assertEqual(len({x['origin'] for x in deliveries}), 1)
            manifest = root/'manifest.json'
            meta = json.loads(manifest.read_text())
            meta['decisions'][key+'-ack3']['deliveries'].pop()
            manifest.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'inconsistent decision'):
                report(root)
