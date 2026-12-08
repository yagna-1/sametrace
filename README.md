# SameTrace

**Same trace. Different outcome.**

Which records let you prove what an AI agent actually changed?

A Git tool reports that it deleted a review branch. A Redis tool reports that one subscriber received an incident brief. A SQL tool reports that it deleted a record. Each answer can be identical across two executions even when the answer to the incident question changes.

**[Open the interactive replay](docs/demo.html)** to see two executions with matching tool evidence. Reveal the provider state, then switch among the records an auditor could keep.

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

See the [study](docs/study.md) and [evidence contract](docs/evidence.md) for controls, prior art, and scope.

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

`verdicts.json` maps every input hash to its answer. For the trust and data semantics needed to score a packet, use [the evidence contract](docs/evidence.md). The checked-in study tests instrumentation and an evidence-based auditor. It has no live frontier-model scores.

## Recorded inputs

- [Provider recording](results/pilot.json) with native tool responses, scoped receipts, and oracle witnesses.
- [Raw SDK recording](results/sdk-pilot.json) with exported traces and span payloads.
- [Study](docs/study.md) with scoring, findings, and limits.
