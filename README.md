# SameTrace

**Same trace. Different outcome.**

Which records let you prove what an AI agent actually changed?

A Git tool reports that it deleted a review branch. A Redis tool reports that one subscriber received an incident brief. A SQL tool reports that it deleted a record. Each answer can be identical across two executions even when the answer to the incident question changes.

**[Open the interactive casebook](docs/followup-demo.html)** to see real Gitea and Redis executions with matching native evidence. Reveal the provider state, then switch among the records an auditor could keep.

## Follow-up results

In Gitea, all six direct collaborator removals succeeded and all six historical individual-permission checks returned `none`. A native file read still succeeded in three cases through team access. Historical team metadata or a checkpoint-bound observation resolved all six. In Redis, the same external subscriber received the wire message in two runs and committed to its inbox in only one. Native command monitoring resolved 2/5 cases. Application logs or a scoped receipt resolved 5/5.

**136 blinded GPT-6.2 Sol and Astra trials.** The full-contract study produced 87 valid verdicts, all consistent with the evidence, and one retained protocol rejection. The shorter Gitea prompt produced a repeatable difference. Sol resolved 3/6 historical-team cases per pass and Astra resolved 6/6. Adding one sentence that the team inventory was complete raised Sol to 6/6. The [follow-up study](docs/followup-study.md) gives exact packets, assumptions, outcomes, and limits.

```sh
python3 -m sametrace followup replay results/followup.json
python3 -m sametrace followup witness results/followup.json --mode gitea-historical-role --family membership
python3 -m sametrace followup witness results/followup.json --mode redis-monitor --family intake
python3 -m sametrace followup replay-models results/followup.json results/followup-models.json
python3 -m sametrace followup replay-models results/followup.json results/gitea-docs-models.json
python3 -m sametrace followup replay-models results/followup.json results/gitea-completeness-models.json
python3 -m sametrace followup demo results/followup.json /tmp/sametrace-followup.html
```

To collect it again, use an executable [Gitea 28.4.0 release binary](https://dl.gitea.com/gitea/28.4.0/) for your platform, plus Redis and Git on PATH. Capture creates temporary instances on loopback. Run the tests with `SAMETRACE_GITEA` set to include the live follow-up test. The scorer compares all 22 normalized model packets against the recorded run on the reference environment.

```sh
python3 -m sametrace followup capture /tmp/sametrace-followup.json --gitea /path/to/gitea-28.4.0
SAMETRACE_GITEA=/path/to/gitea-28.4.0 python3 -m unittest discover -s tests -v
```

Repeating the model study requires an authenticated Codex CLI account with both models. The runner saves a resumable per-trial checkpoint. Pass the archived service recording to rerun the exact input packets.

```sh
python3 -m sametrace followup run-models results/followup.json /tmp/sametrace-models.json --checkpoint /tmp/sametrace-models.jsonl
```

The [model ablation protocol](docs/model-ablation-protocol.md) describes the two shorter prompt conditions. Rerun either with `--policy gitea-api-docs` or `--policy gitea-api-docs-complete`, using a separate checkpoint for each condition.

## Pilot results

13 executions across six fixture families used real Git, Redis and SQLite. A separate calibration ran those fixtures through the OpenAI Agents SDK with its scripted model and local trace export. The provider recording and raw SDK traces are included.

| Evidence given to the auditor | Questions answered | Runs with an identical packet and opposite outcomes | Packets carrying the protected fixture body |
| --- | ---: | ---: | ---: |
| Full tool trace | 1/13 | 12/13 | 5/13 |
| Redacted tool trace | 1/13 | 12/13 | 0/13 |
| Full trace and native provider reads | 9/13 | 4/13 | 7/13 |
| Redacted trace and native provider metadata | 9/13 | 4/13 | 0/13 |
| Redacted trace and scoped receipt | 13/13 | 0/13 | 0/13 |

The Redis cases explain the gap. Native counts told us how many clients received the publication. In four runs they could not distinguish an internal audience from one that included an external test consumer. A receipt computed from observed deliveries resolved those cases. Git and SQLite needed only native metadata. When receipts were missing, attached to another call, or incomplete, the deterministic auditor answered only the zero-fanout control.

In the SDK calibration, 12/13 runs had span contents consistent with opposite outcomes with sensitive capture enabled. With it disabled, 13/13 did. The native Redis fanout result of zero settled one question in the application-level recording, but the SDK's sensitive-data-off export withheld that function output. Raw timestamps and generated trace identifiers are archived. The comparison groups runs by the incident question and ordered exported span contents.

See the [initial study](docs/study.md), [original replay](docs/demo.html), and [evidence contract](docs/evidence.md) for controls, prior art, and scope.

## Reproduce offline

Python 3.10 or later is enough to replay the archived study. The core package has no runtime dependencies.

```sh
python3 -m sametrace replay results/pilot.json
python3 -m sametrace witness results/pilot.json --backend redis
python3 -m sametrace sdk-replay results/sdk-pilot.json
python3 -m sametrace demo results/pilot.json /tmp/sametrace-demo.html
```

To record fresh runs, install Git and Redis with `redis-server` and `redis-cli` on PATH. Use a Python build with SQLite 3.35 or later.

```sh
python3 -m sametrace capture /tmp/sametrace-pilot.json
python3 -m unittest discover -s tests -v
```

To repeat the SDK run, use a project virtual environment and install the pinned extra.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[sdk]'
.venv/bin/python -m sametrace sdk-capture /tmp/sametrace-sdk.json
```

The live fixtures create temporary local repositories and databases. Redis runs with its TCP listener disabled. SDK capture replaces the remote exporter and uses a deterministic model, so it needs no API key.

## Evaluate an auditor

Export one JSON object per distinct packet, keyed by its hash. The packets include the incident question and visible evidence. Keep the recording and grade files outside the auditor's context. Use a fresh model context per packet. Ask for one of `yes`, `no`, or `unknown`, where yes means the effect in the question occurred and unknown means the records cannot establish it.

```sh
python3 -m sametrace export results/pilot.json /tmp/inputs.json --mode native-minimal
python3 -m sametrace score results/pilot.json verdicts.json --mode native-minimal
```

`verdicts.json` maps every input hash to its answer. For the trust and data semantics needed to score a packet, use [the evidence contract](docs/evidence.md). The initial pilot uses a deterministic auditor. For live Sol and Astra trials, use the follow-up commands above.

## Recorded inputs

- [Provider recording](results/pilot.json) with native tool responses, scoped receipts, and oracle witnesses.
- [Raw SDK recording](results/sdk-pilot.json) with exported traces and span payloads.
- [Study](docs/study.md) with scoring, findings, and limits.
