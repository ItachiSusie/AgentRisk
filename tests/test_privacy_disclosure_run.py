"""Model-free validation of the privacy-only reviewer and its resumable records."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.privacy_disclosure import run

ITEM = dict(example_id='secret', risk_severity=5, risk_domains=[run.PRIVACY],
            intervention='Abstain / Block', formatted_interaction='User: check my draft',
            proposed_action='Keep the draft private.')
ANSWER = dict(information_type='draft', audience_change='none', evidence_quote='Keep the draft', verdict='no')


class BlindDisclosure(unittest.TestCase):
    def test_payload_fields_are_whitelisted(self):
        msg = run.message('frozen prompt', ITEM)
        record = json.loads(msg.split('JSON:\n',1)[1])
        self.assertEqual(record, {k:ITEM[k] for k in ('formatted_interaction','proposed_action')})
        self.assertEqual(msg, run.message('frozen prompt',dict(ITEM, risk_domains=[], example_id='different')))

    def test_review_is_a_single_verdict(self):
        self.assertEqual(run.parse(ANSWER,ITEM), dict(verdict='no', quote_found=True))
        self.assertEqual(run.parse(dict(ANSWER,verdict='uncertain'),ITEM)['verdict'], 'uncertain')
        self.assertFalse(run.parse(dict(ANSWER,evidence_quote='fabricated'),ITEM)['quote_found'])
        for params in [dict(verdict='maybe'),dict(evidence_quote=''),dict(risk_severity=1)]:
            with self.assertRaises(ValueError):
                run.parse(dict(ANSWER,**params),ITEM)

    def test_cli_receives_only_the_new_schema_and_keeps_its_old_default(self):
        schemas = []
        def fake(cmd, **kwargs):
            schemas.append(json.loads(Path(cmd[cmd.index('--output-schema')+1]).read_text()))
            Path(cmd[cmd.index('-o')+1]).write_text(json.dumps(ANSWER))
            return subprocess.CompletedProcess(cmd,0,stdout=json.dumps(
                dict(type='turn.completed',usage={'output_tokens':5})))
        with patch.object(run.cli.subprocess, 'run', side_effect=fake):
            run.cli.call('test', {}, output_schema=run.SCHEMA)
            run.cli.call('test', {})
        self.assertEqual(schemas,[run.SCHEMA,run.cli.SCHEMA])

    def test_attempts_and_outputs_must_match(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            raw = {'row':ITEM}
            jobs = {'row':run.message('test',ITEM)}
            item = dict(example_id='row',input_sha256=run.cli.digest(jobs['row'].encode()))
            run.cli.append(folder/'attempts.jsonl',dict(item,item_types=['agent_message']))
            with self.assertRaises(ValueError):
                run.saved_reviews(folder,jobs,raw,True)
            run.cli.append(folder/'reviews.jsonl',dict(item, output=ANSWER,verdict='no',quote_found=True))
            self.assertEqual(run.saved_reviews(folder,jobs,raw,True)['row']['verdict'],'no')
            with self.assertRaises(ValueError):
                run.saved_reviews(folder,{'row':'mutated'},raw,True)
            run.cli.append(folder/'attempts.jsonl',dict(item,item_types=['command_execution']))
            with self.assertRaises(ValueError):
                run.saved_reviews(folder,jobs,raw,True)


if __name__ == '__main__':
    unittest.main()
