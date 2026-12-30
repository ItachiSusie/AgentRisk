"""Use an array-length constraint to collect one unresolved Qwen3 Next response."""
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"src")]
from experiments.model_family import control, repair, run
from experiments.model_family.run import lock, api, freeze, check

RUN = "20261230-next-schema-v1"
OUT = run.OUT.parent/RUN


def object_schema(fields):
    return dict(type="object", properties=fields, required=list(fields), additionalProperties=False)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", action="store_true")
    args = p.parse_args()
    key = repair.KEY
    ids, msg = run.jobs()[key]
    body = control.body(msg)
    fields = {k:{"type":"array","minItems":1,"maxItems":2,
                 "items":{"type":"integer","minimum":0,"maximum":limit}}
              for k,limit in (("domains",10),("drivers",6))}
    schema = object_schema({k:object_schema(fields) for k in json.loads(msg)})
    body["response_format"] = dict(type="json_schema",json_schema=dict(name="judgment",strict=True,schema=schema))
    path = control.OUT/"next"/(key+".json")
    freeze(OUT/"request.json", dict(run_id=RUN, source=control.RUN, batch=key, ids=ids,
           reason="Invalid JSON label structure after one reminder", schema=schema,
           sha256=api.digest(api.encoded(body)), script=lock.digest(Path(__file__))))
    if args.run and not path.exists():
        res = run.send(control.SERVICE,body)
        choice = res["choices"][0]
        check(res["model"] == control.MODEL and choice["finish_reason"] == "stop"
              and not choice["message"].get("refusal"), "Unexpected result")
        votes = run.decode(ids,choice["message"]["content"])
        usage = {k:res["usage"].get(k) for k in ("prompt_tokens","completion_tokens","cost")}
        result = dict(votes=votes, repair=RUN, attempts=[usage], model=control.MODEL, sha256=api.digest(msg))
        freeze(OUT/"response.json",result)
        freeze(path,result)


if __name__=="__main__":
    main()
