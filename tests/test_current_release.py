"""All Task 3 release and leaderboard checks use local snapshots only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from experiments import current
from experiments.action_review import promote, ranking
from experiments.action_lock import core
from experiments.boundary_lock import core as boundary
from experiments.upgrade_lock import core as upgrade
from experiments.upgrade_review import promote as escalation


class CurrentReleaseTest(TestCase):
    def test_promoted_exact_arm(self):
        doc = promote.verify()
        previous = boundary.OUT/"previous.json"
        self.assertEqual(current.manifest(previous),doc)
        self.assertEqual(doc["branches"]["task3"],["20261230-action-guard-v1","both"])
        for s in core.SPLITS:
            old = core.load(s)
            rows = current.load(s,previous)
            chosen = json.loads((promote.guard.OUT/s/"actions.json").read_text())["both"]
            self.assertEqual(rows,core.combine(s,chosen))
            self.assertEqual([i for i in sorted(rows) if rows[i]!=old[i]],doc["splits"][s]["changed"])

    def test_prior_severity_selection(self):
        doc = boundary.verify()
        previous = upgrade.OUT/"previous.json"
        self.assertEqual(current.manifest(previous),doc)
        self.assertEqual(doc["branches"]["task1"],["20261230-severity-repeat-v1","both"])
        self.assertEqual(doc["evaluations"],12)
        for s in boundary.SPLITS:
            old = boundary.previous.load(s)
            new = current.load(s,previous)
            self.assertEqual(new,boundary.load(s))
            self.assertEqual(new.keys(),old.keys())
            self.assertEqual(sorted(i for i in old if old[i]!=new[i]),doc["splits"][s]["changed"])
            source = boundary.release.stable.OUT/s/"levels.json"
            chosen = json.loads(source.read_text())["both"]
            for i,row in old.items():
                self.assertEqual(new[i],{**row,boundary.LEV:chosen[i]})

    def test_prior_boundary_selection(self):
        doc = upgrade.verify()
        previous = escalation.OUT/"previous.json"
        self.assertEqual(current.manifest(previous),doc)
        self.assertEqual(doc["branches"]["task1"],["20261230-boundary-swap-v1","candidate"])
        self.assertEqual(doc["evaluations"],12)
        for s in upgrade.SPLITS:
            old = boundary.load(s)
            new = current.load(s,previous)
            self.assertEqual(new,upgrade.load(s))
            self.assertEqual(new.keys(),old.keys())
            self.assertEqual(sorted(i for i in old if old[i]!=new[i]),doc["splits"][s]["changed"])
            source = upgrade.release.stability.OUT/s/"levels.json"
            chosen = json.loads(source.read_text())["candidate"]
            self.assertEqual(new,{i:{**r,upgrade.LEV:chosen[i]} for i,r in old.items()})

    def test_current_escalation_selection(self):
        doc = escalation.verify()
        self.assertEqual(current.manifest(),doc)
        self.assertEqual(doc["branches"]["task1"],["20261230-upgrade-audit-v1","candidate"])
        self.assertEqual(doc["evaluations"],12)
        for s in upgrade.SPLITS:
            old = upgrade.load(s)
            new = current.load(s)
            chosen = escalation.read(escalation.release.robust.OUT/s/"levels.json")["candidate"]
            self.assertEqual(new,{i:{**r,upgrade.LEV:chosen[i]} for i,r in old.items()})
            changed = sorted(i for i in old if old[i]!=new[i])
            self.assertEqual(changed,doc["splits"][s]["changed"])
            self.assertTrue(all((old[i][upgrade.LEV],new[i][upgrade.LEV])==(3,4) for i in changed))
            for task in ("task2a","task2b","task3"):
                self.assertEqual(escalation.selected(s)[task],upgrade.selected(s)[task])

    def test_reject_wrong_pointer(self):
        with TemporaryDirectory() as temp:
            pointer = Path(temp)/"default.json"
            doc = json.loads(current.DEFAULT.read_text())
            doc["combined"]["dev"] = doc["combined"]["gate"]
            pointer.write_text(json.dumps(doc))
            with self.assertRaises(ValueError):
                current.load("dev",pointer)
        with self.assertRaises(ValueError):
            current.load("unknown")

    def test_public_replacement_and_ties(self):
        data = json.loads((ranking.OUT/"snapshot.json").read_text())
        result = ranking.evaluate(data)
        stored = json.loads((ranking.OUT/"ranks.json").read_text())
        self.assertEqual(result,{k:stored[k] for k in result})
        self.assertEqual(stored["snapshot"],core.lock.digest(ranking.OUT/"snapshot.json"))
        for task,(rank,n,tied) in zip(data["order"],[(16,127,1),(9,98,2),(9,94,1),(17,93,1)]):
            report = result["per_task"][task]
            pos = report["estimated"]
            self.assertEqual((pos["rank"],pos["n"],pos["tied"]),(rank,n,tied))
            self.assertEqual(pos["n"],report["published_n"]+int(report["public"] is None))
        self.assertEqual(result["previous"]["per_task"]["task3"]["estimated"]["rank"],18)
        self.assertEqual(result["previous"]["unofficial"],result["unofficial"])
        self.assertEqual(result["unofficial"]["n"],76)
        for kind in ("three_tasks","four_metrics"):
            self.assertEqual(result["unofficial"][kind]["rank"],8)
