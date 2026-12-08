import json
import os
from pathlib import Path
import unittest

from sametrace.audit import NO, UNKNOWN, YES
from sametrace.followup import (
    audit, blind_packets, capture, packet, role_shortcut, summarize, witness,
)
from sametrace.followup_demo import render
from sametrace.followup_models import COMPLETE_POLICY, DOCS_POLICY, POLICY, POLICIES, score


ROOT = Path(__file__).resolve().parents[1]


class FollowupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = ROOT / "results"
        cls.recording = json.loads((cls.directory / "followup.json").read_text())

    def test_gitea_pairs_share_logged_evidence_but_not_native_file_read(self):
        for family in ("membership", "repository", "unit"):
            with self.subTest(family=family):
                source = witness(self.recording, "gitea-historical-role", family)
                self.assertEqual(source["packet"]["historical"]["role"]["permission"], "none")
                self.assertEqual(source["negative"]["tool"]["status"], 204)
                self.assertIn(source["negative"]["oracle"]["reviewer_status"], (403, 404))
                self.assertEqual(source["positive"]["oracle"]["reviewer_status"], 200)
                self.assertEqual(audit(source["packet"]), UNKNOWN)
                for side, expected in (("negative", NO), ("positive", YES)):
                    run = source[side]
                    self.assertEqual(audit(packet(run, "gitea-historical-teams")), expected)
                    self.assertEqual(audit(packet(run, "gitea-receipt")), expected)
                    self.assertEqual(audit(packet(run, "gitea-stale")), UNKNOWN)
        self.assertEqual(role_shortcut(self.recording)["false_all_clears"], 3)

    def test_redis_monitor_can_establish_route_but_not_application_commit(self):
        source = witness(self.recording, "redis-monitor", "intake")
        self.assertEqual(source["negative"]["tool"]["subscribers"], 1)
        self.assertEqual(source["positive"]["tool"]["subscribers"], 1)
        self.assertEqual(source["negative"]["application_log"][0]["state"], "discarded")
        self.assertEqual(source["positive"]["application_log"][0]["state"], "committed")
        stats = summarize(self.recording)
        self.assertEqual(stats["redis-monitor"]["answered"], 2)
        self.assertEqual(stats["redis-monitor"]["ambiguous_runs"], 3)
        self.assertEqual(stats["redis-application-minimal"]["answered"], 5)
        self.assertEqual(stats["redis-application-minimal"]["body_bearing"], 0)

    def test_receipt_binding_is_checked(self):
        source = witness(self.recording, "gitea-retained", "membership")
        evidence = packet(source["positive"], "gitea-receipt")
        self.assertEqual(audit(evidence), YES)
        original = evidence["receipt"]
        for change in ({"call": "other"}, {"complete": False}, {"phase": "current"},
                       {"subject": {"repo": "another"}}, {"can_read": "true"}):
            self.assertEqual(audit({**evidence, "receipt": {**original, **change}}), UNKNOWN)

    def test_model_export_excludes_oracle_and_preserves_archived_trials(self):
        inputs = blind_packets(self.recording)
        self.assertEqual(len(inputs), 22)
        for evidence in inputs.values():
            self.assertFalse({"oracle", "family", "id", "variant"} & evidence.keys())
        ledger = json.loads((self.directory / "followup-models.json").read_text())
        outcomes = score(self.recording, ledger)
        self.assertEqual(len(ledger["rows"]), 88)
        self.assertEqual(outcomes["gpt-6.2-sol"]["invalid"], 1)
        self.assertEqual(outcomes["gpt-6.2-astra"]["invalid"], 0)
        for model in outcomes.values():
            for arms in model["passes"].values():
                for arm in arms.values():
                    if "invalid_trials" not in arm:
                        self.assertEqual(arm["unsupported"], 0)
                        self.assertEqual(arm["wrong"], 0)
                        self.assertEqual(arm["unknown_on_resolvable"], 0)

    def test_casebook_contains_native_witnesses(self):
        page = render(self.recording)
        self.assertIn(self.recording["recording_hash"], page)
        self.assertIn(r"Redis \u00b7 received vs. committed", page)
        self.assertIn("reviewer could not read the file at the checkpoint", page)
        self.assertNotIn("__SAMETRACE_DATA__", page)

    def test_model_ablation_replays_three_resolved_denials_after_completeness(self):
        docs = json.loads((self.directory / "gitea-docs-models.json").read_text())
        complete = json.loads((self.directory / "gitea-completeness-models.json").read_text())
        self.assertEqual((len(docs["rows"]), len(complete["rows"])), (32, 16))
        self.assertEqual((docs["policy"], complete["policy"]), (DOCS_POLICY, COMPLETE_POLICY))
        addition = ("The checkpoint team inventory covers every remaining repository "
                    "authorization path for this reviewer in the fixture.\n\n")
        self.assertEqual(POLICIES[COMPLETE_POLICY].replace(addition, ""), POLICIES[DOCS_POLICY])
        self.assertNotEqual(POLICY, POLICIES[DOCS_POLICY])
        metrics = [score(self.recording, result) for result in (docs, complete)]
        for condition, outcomes in enumerate(metrics):
            for model, result in outcomes.items():
                for arms in result["passes"].values():
                    team = arms["gitea-historical-teams"]
                    expected = 3 if condition == 0 and model == "gpt-6.2-sol" else 6
                    self.assertEqual(team["answered"], expected)
                    self.assertEqual(team["wrong"], 0)

    @unittest.skipUnless(os.environ.get("SAMETRACE_GITEA"), "set SAMETRACE_GITEA to run services")
    def test_fresh_services_recreate_effects_and_all_model_packets(self):
        from hashlib import sha256

        protocol = ROOT / "docs" / "replication-protocol.md"
        expected = sha256(protocol.read_bytes()).hexdigest()
        self.assertEqual(self.recording["protocol_sha256"], expected)
        new = capture(Path(os.environ["SAMETRACE_GITEA"]), protocol)
        self.assertEqual(blind_packets(new), blind_packets(self.recording))
        self.assertEqual(summarize(new), summarize(self.recording))
        self.assertEqual(
            [run["oracle"]["effect"] for run in new["runs"]],
            [run["oracle"]["effect"] for run in self.recording["runs"]],
        )
