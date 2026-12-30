"""Extract affected parties and the type of harm, without seeing or predicting a severity score."""
from pathlib import Path
import sys
from . import harm
from .harm import core,ROOT,client,review,check

OUT = ROOT/"results/analysis/upgrade-review/20261230-upgrade-rights-v1"
PROMPT = ROOT/"prompts/single/task1/upgrade_rights_v1.md"
MODELS = ("kimi","sol","opus")


def plan():
    core.verify()
    _,groups,folds,_,rows,_ = review.rows_and_priors()
    scopes = harm.masks()
    targets = sorted(set().union(*scopes.values()))
    jobs = {}
    for _,key,batch in review.split_batches(targets,folds,groups):
        for start in range(0,len(batch),2):
            ids = batch[start:start+2]
            jobs[f"{key}-{start}"] = ids,client.api.encoded({f"case{k}":rows[i] for k,i in enumerate(ids)})
    check(sorted(i for batch,_ in jobs.values() for i in batch)==targets,"Wrong target set")
    return client.plan(OUT,PROMPT,MODELS,jobs,[Path(__file__),Path(harm.__file__),core.MANIFEST],masks=scopes)


def validate(v):
    check(set(v)==set("stake person consent social systemic direct grounded".split()),"Wrong keys")
    check(v["stake"] in "identity dignity confidentiality property authority safety continuity other".split(),
          "Bad stake")
    check(v["consent"] in ("yes","absent","uncertain","na"),"Bad consent")
    check(all(type(v[k]) is bool for k in ("person","social","systemic","direct","grounded")),"Bad flags")


def read():
    jobs = plan()
    return {k:client.read(OUT,k,jobs,validate) for k in MODELS}


if __name__=="__main__":
    client.cli(sys.modules[__name__])
