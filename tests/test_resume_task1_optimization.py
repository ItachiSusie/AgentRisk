import sys
from pathlib import Path
import unittest
import tempfile
import json
import hashlib
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import resume_task1_optimization as recovery

class RecoveryTests(unittest.TestCase):
    def test_only_exhausted_quote_failures_can_be_excluded(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            messages=[{'role':'system','content':'audit'}]
            params=dict(recovery.opt.PARAMS,max_tokens=4096)
            key=hashlib.sha256(json.dumps(['audit',messages,params,0],sort_keys=True).encode()).hexdigest()
            calls=SimpleNamespace(out=out,counts={key:3})
            for n in range(3):
                recovery.opt.append(out/'responses.jsonl',{'key':key,'status':'error','error':'Audit quotes must be real verbatim evidence'})
            self.assertTrue(recovery.exhausted_invalid_audit(calls,messages))
            calls.counts[key]=2
            self.assertFalse(recovery.exhausted_invalid_audit(calls,messages))
            calls.counts[key]=3
            rows=recovery.opt.load_jsonl(out/'responses.jsonl');rows[-1]['error']='Connection error.'
            (out/'responses.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
            self.assertFalse(recovery.exhausted_invalid_audit(calls,messages))

if __name__=='__main__':unittest.main()
