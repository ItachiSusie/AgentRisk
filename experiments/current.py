"""Read the project default. Historical reports should pin the versioned manifest instead."""
import json

from experiments.frozen_actions import lock

DEFAULT = lock.ROOT/"results/DEFAULT.json"


def manifest(pointer=DEFAULT):
    ref = json.loads(pointer.read_text())
    path = lock.ROOT/ref["manifest"]
    lock.check(lock.digest(path)==ref["sha256"],"Changed default manifest")
    doc = json.loads(path.read_text())
    lock.check(doc["run_id"]==ref["run_id"] and doc["policy"]==ref["policy"] and
               {s:x["combined"] for s,x in doc["splits"].items()}==ref["combined"],
               "Wrong default or stale combination")
    return doc


def load(split, pointer=DEFAULT):
    doc = manifest(pointer)
    lock.check(split in doc["splits"],"Unknown cohort")
    meta = doc["splits"][split]
    path = lock.ROOT/meta["combined"]
    lock.check(lock.digest(path)==meta["sha256"],"Changed combined predictions")
    rows = lock.indexed(path)
    lock.check(len(rows)==meta["n"],"Changed cohort size")
    return rows


if __name__=="__main__":
    release = manifest()
    for s,record in release["splits"].items():
        print(release["run_id"],s,len(load(s)),record["metrics"])
