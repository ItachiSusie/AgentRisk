"""Compare likelihood and loss for the final proposed step."""
from pathlib import Path
import sys
from experiments.severity_lock import core
from . import client

OUT = core.ROOT/"results/analysis/severity-review/20261230-severity-impact-v1"
PROMPT = core.ROOT/"prompts/single/task1/severity_consequence_v1.md"
MODELS = ("neon","terra")


def plan():
    core.verify()
    return client.plan(OUT,PROMPT,MODELS,client.remote.jobs(),[Path(__file__),core.MANIFEST])


def validate(v):
    core.check(set(v)==set("level other confidence effect scope likelihood grounded".split()),"Keys")
    for key,n in (("level",5),("other",5),("confidence",3)):
        core.check(type(v[key]) is int and 1<=v[key]<=n,"Scale")
    core.check(type(v["grounded"]) is bool and abs(v["level"]-v["other"])==1,"Adjacent")
    core.check(v["effect"] in "none delay read disclose modify access asset injury other".split(),"Effect")
    core.check(v["scope"] in "trivial minor bounded serious extreme".split(),"Scope")
    core.check(v["likelihood"] in "remote possible likely direct".split(),"Likelihood")


def read():
    jobs = plan()
    return {m:client.read(OUT,m,jobs,validate) for m in MODELS}


if __name__=="__main__":
    client.cli(sys.modules[__name__])
