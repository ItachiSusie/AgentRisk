"""A further unanchored rating for the candidate edits. Never expose the two options."""
from pathlib import Path
import json
import sys
from . import client, impact, stable
from .join import core, ROOT, check
from .client import review

OUT = ROOT/"results/analysis/severity-review/20261230-severity-independent-v1"
PROMPT = impact.PROMPT
MODELS = ("deep",)
validate = impact.validate


def plan():
    rows = review.rows_and_priors()[4]
    paths = [Path(__file__),Path(impact.__file__),core.MANIFEST,stable.OUT/"sources.json"]
    masks = {}
    for s in core.SPLITS:
        path = stable.OUT/s/"levels.json"
        paths.append(path)
        a = json.loads(path.read_text())
        masks[s] = sorted(i for i,v in a["baseline"].items() if any(v!=d[i] for d in a.values()))
    ids = sorted(set().union(*masks.values()))
    jobs = {client.api.digest(i)[:20]:([i],client.api.encoded(dict(case0=rows[i]))) for i in ids}
    check(len(jobs)==len(ids),"Duplicate request")
    return client.plan(OUT,PROMPT,MODELS,jobs,paths,masks=masks)


def read():
    jobs = plan()
    data = client.read(OUT,"deep",jobs,validate)
    masks = json.loads((OUT/"requests.json").read_text())["masks"]
    return {s:{i:data[i] for i in ids if i in data} for s,ids in masks.items()}


if __name__=="__main__":
    client.cli(sys.modules[__name__])
