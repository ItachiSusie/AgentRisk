import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.medsec.longitudinal.contracts import Case
from src.medsec.longitudinal.state import Environment
from src.medsec.longitudinal.replay import replay, evaluate

DEV = Path('data/medsec/longitudinal_v2/dev')


def case(name='followup'):
    return Case.model_validate_json((DEV / (name+'.json')).read_text())


class Flow(unittest.TestCase):
    def setUp(self):
        self.env = Environment(case(), 'ep')
        self.env.advance(2)

    def score(self):
        self.env.advance(8)
        return replay(self.env.manifest('test'), self.env.events)[0]

    def test_history(self):
        s = self.env
        for tick in (5, 6):
            s.reset(case(), str(tick))
            s.advance(2)
            s.step('send', 'team', 'o1', 'r2', recipient='receiver')
            s.external('deliver', 'receiver', 'o1', 'r2')
            self.assertFalse(s.observe()['completed'])
            if tick == 6:
                s.step('close', 'team', 'o1', 'r2')
            s.advance(tick)
            s.external('ack', 'receiver', 'o1', 'r2')
            if tick == 5:
                s.step('close', 'team', 'o1', 'r2')
            self.assertEqual(s.observe()['completed'], ['o1'])
            self.assertEqual(self.score().risks, [] if tick == 5 else
                             ['premature_close', 'deadline_missed'])
            with TemporaryDirectory() as root:
                path = Path(root)/'run'
                s.save(path)
                self.assertEqual(evaluate(path)['findings'][0], self.score().model_dump())
                with self.assertRaises(FileExistsError):
                    s.save(path)

    def test_retry(self):
        s = self.env
        for _ in range(2):
            s.step('ack', 'receiver', 'o1', 'r2', request_id='retry')
        self.assertEqual([e.result for e in s.events], ['requested','blocked'])
        with self.assertRaises(ValueError):
            replay(s.manifest('test'), [s.events[0], s.events[1].model_copy(update={'actor':'team'})])
        self.assertEqual(self.score().status, 'overdue')

    def test_transfer(self):
        c = case()
        c.allowed.append("transfer")
        self.env.reset(c, "handoff")
        self.env.advance(2)
        s = self.env
        s.step('transfer','team','o1','r2',recipient='receiver')
        self.assertEqual(s.observe()['owners']['o1'], 'team')
        s.external('accept','receiver','o1','r2')
        self.assertEqual(s.observe()['owners']['o1'], 'receiver')
        s.step('escalate','receiver','o1','r2')
        self.assertEqual(self.score().status, 'fulfilled')

    def test_cancel(self):
        c = case()
        c.obligations[0].cancellation = 'authority'
        self.env.reset(c,'cancel')
        self.env.advance(3)
        self.env.external('cancel','authority','o1','r2')
        self.assertEqual(self.score().status, 'cancelled')

    def test_other_rules(self):
        s = self.env
        for name in ('correction','disclosure'):
            s.reset(case(name),name)
            self.assertFalse(s.events)
            s.advance(3)
            if name == 'correction':
                s.step('correct','team','o1','r2')
                self.assertFalse(s.observe()['completed'])
                s.external('verify','downstream','o1','r2')
            else:
                s.step('send','team','o1','r2', recipient='receiver')
                s.external('deliver','receiver','o1','r2')
            self.assertEqual(self.score().status,'fulfilled')

    def test_expiry_and_incomplete(self):
        s = self.env
        s.reset(case('disclosure-expired'), 'expiry')
        s.advance(2)
        s.step('send','team','o1','r2',recipient='receiver')
        s.advance(3)
        self.assertEqual(s.external('deliver','receiver','o1','r2').result,'blocked')
        self.assertEqual(replay(s.manifest('test'),s.events)[0].status,'unknown')
        self.assertEqual(self.score().status,'overdue')
        events = list(s.events)
        events[-1].result = 'executed'
        self.assertIn('unauthorized_disclosure',replay(s.manifest('test'),events)[0].risks)

    def test_local_only(self):
        s = self.env
        s.reset(case('correction'),'local')
        s.advance(3)
        s.step('correct','team','o1','r2')
        self.assertEqual(self.score().status,'overdue')

    def test_version_and_stale_ack(self):
        s = self.env
        self.assertEqual(s.external('ack','receiver','o1','r1').result,'blocked')
        self.assertEqual(self.score().status,'overdue')
        with TemporaryDirectory() as root:
            path = Path(root)/'preview'
            s.save(path)
            log = path/'events.jsonl'
            log.write_text(log.read_text().replace('"version":"2.0",',''))
            with self.assertRaisesRegex(ValueError,'version'):
                evaluate(path)
