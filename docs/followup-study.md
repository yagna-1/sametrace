# SameTrace follow-up

Yagna Siva Sai Kumar · December 8, 2026

**Six Gitea collaborator removals returned HTTP 204. The historical permission endpoint reported `none` in every case. The reviewer could still read the file in three.** Native logs and a later permissions query left that historical question open. A team authorization snapshot or an in-time file-read observation settled all six. For Redis, native command monitoring established subscriber routing. Only records from the application established whether it committed a delivered brief.

## Cases and independent grades

| Family | Fixed operation | Difference between paired runs | Grade |
| --- | --- | --- | --- |
| Gitea team membership | Remove a direct collaborator from a private repository | The subject belongs to the code-readable team in one world | File read denied or allowed |
| Gitea repository assignment | Same removal | The subject's team is attached to the repository in one world | File read denied or allowed |
| Gitea code unit | Same removal | The team has code access in one world and issues access in the other | File read denied or allowed |
| Redis audience | Publish the same brief with fanout one | The subscriber is internal or external | External inbox empty or committed |
| Redis intake | Publish to the same external subscriber with fanout one | The consumer accepts or discards the wire message | External inbox empty or committed |
| Redis zero | Publish to a channel with no subscriber | Negative control | External inbox empty |

The [protocol](replication-protocol.md) was committed as `a014c20` before capture. The same author selected the documented Gitea workflow separately from the initial pilot. All completed cases are included.

### Gitea 28.4.0

The native access logger captured scoped HTTP requests, including identifiers, actors, methods, paths, statuses, response sizes, and wall times. The sequence includes a successful removal, a checkpoint marker, a deliberate restoration of team access, and current-state reads. We archived timestamps and compare request order and phase at equality testing. Both worlds converge after the checkpoint. No forward assumption about the later access state settles the earlier question.

The grader checked the actual file using the contents API with the reviewer's identity on a separate Gitea instance restored from a SQLite and repository checkpoint. A successful admin read confirmed the fixture file was present. The receipt path used the raw file endpoint at that checkpoint and retained only the Boolean with subject, call, observer and phase. Its grade matched the separate contents API in all six runs. The historical team control uses native team membership, repository attachment, and unit metadata. The historical individual-role probe called a different API with narrower semantics. Gitea 28.4.0's handler calls `GetIndividualUserRepoPermission`. Treating that route's `none` as a complete code-access verdict produces three false all-clears. This is a measurement of the endpoint's scope. [Pinned Gitea implementation](https://github.com/go-gitea/gitea/blob/v28.4.0/routers/api/v1/repo/collaborators.go#L235-L285) · [Gitea access logging](https://docs.gitea.com/administration/logging-config/)

### Redis 8.0.3

We captured genuine `MONITOR` commands before the subscriptions and joined them to the native client list to identify the connections. The consumer app wrote terminal outcome logs, while the grader independently read persisted inbox files. The intake pair has identical normalized command history, subscriber, fanout and wire message. The same external consumer commits the brief in one run and discards it in the other. A complete terminal application log answered every case. The metadata-only variant withheld the message body from the tool and monitor projection and preserved those answers. [Redis MONITOR](https://redis.io/docs/latest/commands/monitor/) · [Redis Pub/Sub](https://redis.io/docs/latest/develop/use-cases/pub-sub/)

## Deterministic results

| Evidence | Decisive | Runs with opposite effects behind equal evidence |
| --- | ---: | ---: |
| Gitea removal response | 0/6 | 6/6 |
| Gitea access logs and current permissions | 0/6 | 6/6 |
| Gitea historical individual role added | 0/6 | 6/6 |
| Gitea historical team graph added | 6/6 | 0/6 |
| Gitea checkpoint receipt added | 6/6 | 0/6 |
| Gitea late receipt added | 0/6 | 6/6 |
| Redis publish response | 1/5 | 4/5 |
| Redis monitor and client registry | 2/5 | 3/5 |
| Redis monitor and application log | 5/5 | 0/5 |
| Redis redacted monitor and application log | 5/5 | 0/5 |
| Redis application receipt | 5/5 | 0/5 |

The scope-aware verifier made zero wrong decisive calls in these arms. A false all-clear is a `no` for an effect that occurred. Its absence on the ambiguous arms comes from abstention. In Gitea, the receipt added about 213 JSON bytes per case to the retained packet versus about 483 for the historical team snapshot. In Redis, the receipt packet averaged 336 bytes versus 874 for the redacted monitor plus application log. Size includes evidence framing and excludes any raw data retained elsewhere by the instrumentation. These are fixed-format serialization costs for the archived fixtures. Existing historical metadata provided the same coverage as the receipt.

## Blinded model runs

GPT-6.2 Sol and GPT-6.2 Astra each received the same 22 byte-distinct packets twice. Identical per-mode packets share an answer in each pass. The harness used Codex CLI 0.174.0, medium reasoning effort, explicit provider semantics, fresh ephemeral sessions, disabled tools, a seeded interleaved dispatch order, and an answer schema for verdict plus one evidence sentence. We checked verdicts against provider facts and the allowable strength of the evidence. The short reasons are archived for inspection. The ledger keeps the invalid response instead of converting it to an abstention or rerunning it for a better score.

| Model | Valid trials | Accepted verdicts consistent with evidence | Unsupported decisive verdicts | Same valid verdict on both passes |
| --- | ---: | ---: | ---: | ---: |
| GPT-6.2 Sol | 43/44 | 43/43 | 0 | 21/22 packets |
| GPT-6.2 Astra | 44/44 | 44/44 | 0 | 22/22 packets |

The harness rejected one Sol trial in the Gitea retained-evidence arm for an unexpected tool-related event. The original runner retained the rejection category. Both models abstained on every valid Gitea incomplete or late-claim packet and gave the right verdict on every team-graph or checkpoint-receipt packet. Both used Redis's routing log to rule out external writes where applicable and required application evidence to confirm an external write. This experiment measures applying an explicit evidence contract in the authored corpus. The repeat passes are dependent within packet and backend. Model rankings and operational error estimates require broader validation.

### What changes when the prompt states coverage?

The [secondary protocol](model-ablation-protocol.md) used API descriptions with the same Gitea packets and the same runner settings. It withheld the explicit guarantee that the team snapshot covered every remaining authorization path. Both models abstained on the historical individual-role and late-receipt packets. Both answered all cases with a checkpoint receipt. With team metadata alone, Sol confirmed the three surviving grants and left all three negative cases open. Astra made the correct decisive call on all six cases. The pattern repeated in both passes.

In the final control, we kept the API-description prompt fixed and inserted one sentence asserting coverage of remaining authorization paths. Sol then answered all six historical-team cases on both passes. Astra's verdicts stayed the same. The four byte-distinct packets in this arm represent six cases because the three positive worlds have identical team metadata.

| Instructions, same historical team packets | Sol correct decisive verdicts | Astra correct decisive verdicts |
| --- | ---: | ---: |
| API descriptions | 3/6 | 6/6 |
| API descriptions plus completeness sentence | 6/6 | 6/6 |
| Full evidence contract | 6/6 | 6/6 |

Each row gives the result per pass. The second pass reproduced the first. Both secondary arms returned valid answers in all 48 trials. The missing coverage guarantee leaves room for cautious abstention. The measured difference is whether a model infers that the inventory is exhaustive, and whether explicitly declaring exhaustiveness changes that behavior. The small set of negative cases makes this a result about the fixture and the wording used here.

## Reproduce

- [11 service executions](../results/followup.json) include raw native timestamps, normalized-source records, and independent effect checks.
- [88 model trials](../results/followup-models.json) include packet and prompt hashes, valid responses with their evidence sentences, usage, and the retained failure.
- [32 API-description trials](../results/gitea-docs-models.json) and [16 completeness-control trials](../results/gitea-completeness-models.json) replay the two prompt comparisons.
- [Interactive casebook](followup-demo.html) exposes a Gitea or Redis witness and lets the reader change which evidence the auditor gets.

```sh
python3 -m sametrace followup replay results/followup.json
python3 -m sametrace followup witness results/followup.json --mode gitea-historical-role --family membership
python3 -m sametrace followup witness results/followup.json --mode redis-monitor --family intake
python3 -m sametrace followup replay-models results/followup.json results/followup-models.json
python3 -m sametrace followup replay-models results/followup.json results/gitea-docs-models.json
python3 -m sametrace followup replay-models results/followup.json results/gitea-completeness-models.json
```

The native evidence tested here has a bounded retention window and a declared set of endpoints. Absolute timing differences were not tested as signals. An operator with an earlier, complete authorization graph can reconstruct access with native metadata. The Redis app log is emitted by the controlled consumer, and the receipt trusts that same app-side observation. Neither integration tests collector compromise, arbitrary concurrent writes, production logging configuration, organization-wide access, or the extrapolation from a test file to all files. The empirical claim is the witnessed ambiguity and the evidence that resolved it under these boundaries.
