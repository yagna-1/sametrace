"""Command-line entry points for the follow-up recordings."""

import json
from pathlib import Path

from . import followup, followup_models
from .benchmark import save
from .followup_demo import render


def add_parser(subparsers):
    parser = subparsers.add_parser("followup", help="Gitea and Redis experiments and model replays")
    actions = parser.add_subparsers(dest="followup_action", required=True)

    capture = actions.add_parser("capture", help="run fresh local Gitea and Redis executions")
    capture.add_argument("recording", type=Path)
    capture.add_argument("--gitea", type=Path, required=True)
    capture.add_argument("--protocol", type=Path, default=Path("docs/replication-protocol.md"))

    replay = actions.add_parser("replay", help="regrade original evidence without the services")
    replay.add_argument("recording", type=Path)

    witness = actions.add_parser("witness", help="print identical evidence and opposite outcomes")
    witness.add_argument("recording", type=Path)
    witness.add_argument("--mode", choices=followup.MODES, default="gitea-retained")
    witness.add_argument("--family")

    demo = actions.add_parser("demo", help="render a standalone interactive follow-up")
    demo.add_argument("recording", type=Path)
    demo.add_argument("output", type=Path)

    models = actions.add_parser("run-models", help="collect blinded Sol and Astra responses")
    models.add_argument("recording", type=Path)
    models.add_argument("answers", type=Path)
    models.add_argument("--checkpoint", type=Path, required=True)
    models.add_argument("--jobs", type=int, default=4)
    models.add_argument("--policy", choices=followup_models.POLICIES, default=followup_models.DEFAULT_POLICY)

    model_replay = actions.add_parser("replay-models", help="regrade saved model runs offline")
    model_replay.add_argument("recording", type=Path)
    model_replay.add_argument("answers", type=Path)


def run(args):
    action = args.followup_action
    if action == "capture":
        recording = followup.capture(args.gitea, args.protocol)
        save(args.recording, recording)
        print(recording["recording_hash"])
        return
    recording = json.loads(args.recording.read_text(encoding="utf-8"))
    if action == "replay":
        result = {"arms": followup.summarize(recording), "direct_role_shortcut": followup.role_shortcut(recording)}
    elif action == "witness":
        result = followup.witness(recording, args.mode, args.family)
    elif action == "demo":
        args.output.write_text(render(recording), encoding="utf-8")
        return
    elif action == "run-models":
        answers = followup_models.run(recording, args.checkpoint, args.jobs, args.policy)
        save(args.answers, answers)
        result = followup_models.score(recording, answers)
    else:
        answers = json.loads(args.answers.read_text(encoding="utf-8"))
        result = followup_models.score(recording, answers)
    print(json.dumps(result, indent=2))
