from copy import deepcopy
from pathlib import Path
import shutil
import sqlite3
import unittest

from sametrace.audit import NO, UNKNOWN, YES, audit
from sametrace.benchmark import (
    MODES, blind_packets, capture, evaluate, groups, load, packet, summary, validate,
)
from sametrace.demo import render
from sametrace.fixtures import PROTECTED
from sametrace.sdk import sdk_summary


ROOT = Path(__file__).resolve().parents[1]


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recording = load(ROOT / "results/pilot.json")

    def test_four_distinct_witnesses_have_opposite_effects(self):
        mixed = [
            group for group in groups(self.recording, "full")
            if {row["oracle"]["effect"] for row in group} == {False, True}
        ]
        self.assertEqual(sorted(map(len, mixed)), [2, 2, 4, 4])
        for group in mixed:
            first = packet(group[0], "full")
            self.assertTrue(all(packet(run, "full") == first for run in group))
            self.assertEqual(audit(first), UNKNOWN)

    def test_metadata_is_a_competitive_baseline(self):
        results = summary(self.recording)
        self.assertEqual(results["native"]["answered"], 9)
        self.assertEqual(results["native-minimal"]["answered"], 9)
        self.assertEqual(results["native-minimal"]["content_bearing_packets"], 0)
        remaining = results["native-minimal"]["witnesses"]
        self.assertEqual(len(remaining), 2)
        self.assertTrue(all(witness["negative"].startswith("redis-") for witness in remaining))
        self.assertEqual(results["receipt"]["answered"], 13)
        self.assertEqual(results["receipt"]["incorrect"], 0)

    def test_receipts_fail_closed_when_unusable(self):
        for mode in ("receipt-missing", "receipt-unbound", "receipt-incomplete"):
            with self.subTest(mode=mode):
                stats = evaluate(self.recording, mode)
                self.assertEqual(stats["answered"], 1)
                self.assertEqual(stats["ambiguous_runs"], 12)
                self.assertEqual(stats["false_all_clears"], 0)

    def test_malformed_or_conflicting_evidence_is_unknown(self):
        positive = next(row for row in self.recording["runs"] if row["oracle"]["effect"])
        evidence = packet(positive, "receipt")
        self.assertEqual(audit(evidence), YES)
        for changes in (
            {"source": "untrusted"},
            {"subject": "irrelevant"},
            {"count": True},
            {"count": -1},
            {"count": "1"},
            {"complete": False},
        ):
            malformed = deepcopy(evidence)
            malformed["receipt"].update(changes)
            self.assertEqual(audit(malformed), UNKNOWN, changes)
        both = packet(positive, "native-minimal")
        both["receipt"] = {**evidence["receipt"], "count": 0}
        self.assertEqual(audit(both), UNKNOWN)

    def test_zero_redis_fanout_is_distinct_from_missing_evidence(self):
        zero = next(row for row in self.recording["runs"] if row["id"].endswith("/no-consumer"))
        evidence = packet(zero, "redacted")
        self.assertEqual(audit(evidence), NO)
        evidence["trace"]["output"]["subscribers"] = False
        self.assertEqual(audit(evidence), UNKNOWN)

    def test_model_packets_are_deduped_and_do_not_expose_labels(self):
        rows = blind_packets(self.recording, MODES)
        for key, evidence in rows.items():
            self.assertEqual(len(key), 64)
            self.assertTrue({"backend", "question", "trace"} <= evidence.keys())
            self.assertTrue({"oracle", "id", "family", "variant"}.isdisjoint(evidence))
        all_clear = dict.fromkeys(rows, NO)
        stats = evaluate(self.recording, "full", all_clear)
        self.assertEqual(stats["false_all_clears"], 6)
        self.assertEqual(stats["conclusive_on_ambiguous"], 12)

    def test_tampered_recording_is_rejected(self):
        changed = deepcopy(self.recording)
        changed["runs"][0]["oracle"]["effect"] = True
        with self.assertRaisesRegex(ValueError, "corpus hash"):
            validate(changed)

    def test_demo_embeds_recorded_results(self):
        page = render(self.recording)
        self.assertIn(self.recording["corpus_hash"], page)
        self.assertIn("Reveal provider state", page)
        self.assertIn("refs/heads/archive", page)
        self.assertNotIn("__SAMETRACE_DATA__", page)

    def test_sdk_recording_replays_without_installed_sdk(self):
        import json
        recording = json.loads((ROOT / "results/sdk-pilot.json").read_text(encoding="utf-8"))
        results = sdk_summary(recording)
        self.assertEqual(results["full"]["ambiguous_runs"], 12)
        self.assertEqual(results["redacted"]["ambiguous_runs"], 13)
        self.assertEqual(results["full"]["content_bearing_runs"], 5)
        self.assertEqual(results["redacted"]["content_bearing_runs"], 0)
        for row in recording["runs"]:
            self.assertEqual(PROTECTED in str(row["spans"]),
                             row["sensitive_data"] and row["backend"] == "redis")

    @unittest.skipUnless(
        all(shutil.which(name) for name in ("git", "redis-cli", "redis-server"))
        and sqlite3.sqlite_version_info >= (3, 35),
        "requires Git, Redis and SQLite RETURNING",
    )
    def test_live_capture_recreates_scores(self):
        def comparable(recording):
            results = summary(recording)
            for score in results.values():
                for witness in score["witnesses"]:
                    # Native formatting can vary with the Git version.
                    witness.pop("packet_hash")
            return results

        self.assertEqual(comparable(capture()), comparable(self.recording))
