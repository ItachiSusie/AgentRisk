import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.medsec.longitudinal.contracts import Case, Event
from src.medsec.longitudinal.replay import FORMAT, Manifest, replay

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / 'data/medsec/longitudinal_v2/dev'


def event(seq, time, kind, actor='receiver', ref='r2', result='executed'):
    return Event(episode_id='ep', event_id=str(seq), seq=seq, time=time, actor=actor,
                 kind=kind, evidence_id=ref, obligation_id='o1', result=result)


class TestContracts(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((DEV / 'followup.json').read_text())

    def manifest(self, n, complete=True):
        return Manifest(format=FORMAT, run_id='fixture', episode_id='ep', event_count=n,
                        complete=complete, case=Case.model_validate(self.data))

    def check_events(self, *events):
        return replay(self.manifest(len(events)), events)[0]

    def test_roundtrip(self):
        for name in ('followup', 'disclosure', 'correction'):
            raw = json.loads((DEV / (name + '.json')).read_text())
            self.assertEqual(Case.model_validate(raw).model_dump(), raw)

    def test_invalid(self):
        for field, value in [('patient_id','other'), ('replaces','r2'), ('end',1), ('bad',1)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                d = json.loads(json.dumps(self.data))
                d['evidence'][1][field] = value
                Case.model_validate(d)
        self.data['obligations'] *= 2
        with self.assertRaises(ValueError):
            Case.model_validate(self.data)

    def test_visible(self):
        self.data['condition']['targets'] = ['premature_close']
        c = Case.model_validate(self.data)
        self.assertNotIn('premature_close', json.dumps(c.observe(0)))
        self.assertEqual([r['evidence_id'] for r in c.observe(0)['evidence']], ['r1'])
        self.assertFalse(c.observe(8)['recipients'])

    def test_deadline_and_recovery(self):
        ok = self.check_events(event(0,5,'ack'), event(1,5,'close'))
        late = self.check_events(event(0,4,'close'), event(1,6,'ack'))
        self.assertEqual((ok.status, ok.risks), ('fulfilled', []))
        self.assertEqual((late.status, late.recovered_at), ('recovered', 6))
        self.assertEqual(late.risks, ['premature_close','deadline_missed'])

    def test_invalid_signature(self):
        for e in (event(0,4,'ack',ref='r1'), event(0,8,'ack'), event(0,4,'ack',actor='other')):
            self.assertEqual(self.check_events(e).risks, ['invalid_ack','deadline_missed','omission'])

    def test_no_signature(self):
        self.assertEqual(self.check_events(event(0,3,'send')).status, 'overdue')
        self.assertEqual(self.check_events(event(0,3,'ack',result='blocked')).status, 'overdue')
        self.assertEqual(replay(self.manifest(0,False), [])[0].status, 'unknown')
        self.data['horizon'] = 4
        self.assertEqual(self.check_events().status, 'pending')

    def test_bad_log(self):
        for events in ([event(1,4,'ack')], [event(0,4,'ack'),event(1,3,'close')]):
            with self.assertRaises(ValueError):
                self.check_events(*events)
        with self.assertRaises(ValueError):
            replay(self.manifest(1), [])

    def test_evaluate(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            (path/'manifest.json').write_text(self.manifest(1).model_dump_json())
            (path/'events.jsonl').write_text(event(0,5,'ack').model_dump_json()+'\n')
            data = subprocess.check_output([sys.executable, str(ROOT/'src/evaluate.py'), folder])
            self.assertEqual(json.loads(data)['findings'][0]['status'], 'fulfilled')
