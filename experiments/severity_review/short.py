"""One bounded retry for unreadable diagnostic results. Never used for selection."""
import sys
from pathlib import Path
from . import independent, client
from .join import core, ROOT, check

OUT = ROOT/"results/analysis/severity-review/20261230-severity-short-v1"
PROMPT = ROOT/"prompts/single/task1/severity_short_v1.md"
MODELS = independent.MODELS


def validate(v):
    check(set(v)=={"level","grounded"} and type(v["grounded"]) is bool and
          type(v["level"]) is int and 1<=v["level"]<=5,"Invalid short response")


def plan():
    jobs = independent.plan()
    good = client.read(independent.OUT,"deep",jobs,independent.validate)
    missing = {k:j for k,j in jobs.items() if j[0][0] not in good}
    paths = [Path(__file__),independent.OUT/"requests.json",independent.OUT/"deep/coverage.json"]
    return client.plan(OUT,PROMPT,MODELS,missing,paths)


def read():
    return client.read(OUT,"deep",plan(),validate)


if __name__=="__main__":
    client.cli(sys.modules[__name__])
