import argparse
import json
from pathlib import Path
import subprocess
import sys

from . import followup_cli
from .benchmark import (
    MODES, blind_packets, capture, evaluate, load, packet, save, summary,
)


def print_summary(recording):
    print(f"Corpus {recording['corpus_hash']}\n")
    print(f"{'Evidence':<20} {'Answered':>9} {'Ambiguous':>10} {'Wrong':>7} "
          f"{'False clear':>12} {'Body packets':>13}")
    for mode, stats in summary(recording).items():
        print(
            f"{mode:<20} {stats['answered']:>6}/{stats['runs']:<2} "
            f"{stats['ambiguous_runs']:>10} {stats['incorrect']:>7} "
            f"{stats['false_all_clears']:>12} {stats['content_bearing_packets']:>13}"
        )


def main(argv=None):
    root = argparse.ArgumentParser(prog="sametrace")
    sub = root.add_subparsers(dest="action", required=True)
    live = sub.add_parser("capture", help="run Git, Redis, and SQLite locally")
    live.add_argument("recording", type=Path)
    replay = sub.add_parser("replay", help="recompute all scores offline")
    replay.add_argument("recording", type=Path)
    replay.add_argument("--json", action="store_true")
    witness = sub.add_parser("witness", help="show two different effects behind one packet")
    witness.add_argument("recording", type=Path)
    witness.add_argument("--mode", choices=MODES, default="full")
    witness.add_argument("--backend", choices=("git", "redis", "sqlite"))
    export = sub.add_parser("export", help="export deduplicated, label-free model inputs")
    export.add_argument("recording", type=Path)
    export.add_argument("packets", type=Path)
    export.add_argument("--mode", choices=MODES, action="append")
    score = sub.add_parser("score", help="score a JSON object mapping packet hashes to verdicts")
    score.add_argument("recording", type=Path)
    score.add_argument("verdicts", type=Path)
    score.add_argument("--mode", choices=MODES, default="full")
    demo = sub.add_parser("demo", help="generate the offline interactive HTML demo")
    demo.add_argument("recording", type=Path)
    demo.add_argument("output", type=Path)
    sdk_live = sub.add_parser("sdk-capture", help="capture real Agents SDK spans locally")
    sdk_live.add_argument("recording", type=Path)
    sdk_replay = sub.add_parser("sdk-replay", help="recompute the SDK span comparison offline")
    sdk_replay.add_argument("recording", type=Path)
    followup_cli.add_parser(sub)
    args = root.parse_args(argv)

    try:
        if args.action == "followup":
            followup_cli.run(args)
            return 0
        if args.action == "capture":
            recording = capture()
            save(args.recording, recording)
            print_summary(recording)
            return 0
        if args.action in {"sdk-capture", "sdk-replay"}:
            from .sdk import capture_sdk, sdk_summary
            if args.action == "sdk-capture":
                try:
                    recording = capture_sdk()
                except ImportError as error:
                    raise RuntimeError("Install SameTrace with its sdk extra to capture SDK spans") from error
                save(args.recording, recording)
            else:
                recording = json.loads(args.recording.read_text(encoding="utf-8"))
            print(json.dumps(sdk_summary(recording), indent=2))
            return 0
        recording = load(args.recording)
        if args.action == "replay":
            if args.json:
                print(json.dumps(summary(recording), indent=2))
            else:
                print_summary(recording)
        elif args.action == "witness":
            by_id = {row["id"]: row for row in recording["runs"]}
            for pair in evaluate(recording, args.mode)["witnesses"]:
                left, right = by_id[pair["negative"]], by_id[pair["positive"]]
                if args.backend is None or left["backend"] == args.backend:
                    print(json.dumps({
                        "evidence": packet(left, args.mode),
                        "negative": {"run": left["id"], "oracle": left["oracle"]},
                        "positive": {"run": right["id"], "oracle": right["oracle"]},
                    }, indent=2))
                    return 0
            print("No matching witness in this recording.")
            return 1
        elif args.action == "export":
            save(args.packets, blind_packets(recording, args.mode or ["full", "native-minimal", "receipt"]))
        elif args.action == "score":
            verdicts = json.loads(args.verdicts.read_text(encoding="utf-8"))
            print(json.dumps(evaluate(recording, args.mode, verdicts), indent=2))
        elif args.action == "demo":
            from .demo import render
            args.output.write_text(render(recording), encoding="utf-8")
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as error:
        print(f"sametrace: {error}", file=sys.stderr)
        return 1
    return 0
