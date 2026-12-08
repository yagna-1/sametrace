# What can an agent trace prove?

Yagna Siva Sai Kumar · December 8, 2026 · Pilot

## Question

Which records establish a specified downstream effect after an agent acts, and how much protected data must they retain? A witness consists of two executed runs with equal visible evidence and opposite answers to the same incident question. For such a pair, a forced Boolean answer based only on that evidence must be wrong on at least one run. The corpus measures how often this happens in the authored cases. It does not estimate how often it happens in production.

## Design

We executed six authored fixture families against native Git, Redis, and SQLite operations. Each family includes a matched contrast. The scripted tool action stays fixed while one provider state changes: an alternate Git ref, the audience subscribed to a Redis channel, or a retained SQLite body. A zero-subscriber Redis case provides a negative control. No live service, credential, private document, or production trace is involved.

The verifier receives only the incident question and evidence packet. The oracle separately queries the remote Git graph, the fixture consumers' local inboxes, or the physical SQLite application tables. See the [evidence contract](evidence.md) for exact scopes. Evidence equality uses canonical JSON preserving ordered lists, tool arguments and responses, and call bindings. A temporary Git path is replaced by the same fixture alias in every run. Digests label witnesses and detect changes to the archived corpus. Equality itself uses the canonical evidence bytes.

We compare eight evidence modes, including a metadata-only native baseline and missing, wrong-call, and incomplete receipts. The producer can keep source data out of the native metadata baseline and scoped receipts. The body metric counts the number of published packets containing the exact synthetic sensitive string, plus occurrences multiplied by the fixture string's UTF-8 length. It measures a defined form of direct retention. It does not measure information leakage through counts, hashes, or other metadata.

## Results

| Evidence | Answered | Ambiguous runs | Incorrect answers | False all-clears | Body-bearing packets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full tool trace | 1 | 12 | 0 | 0 | 5 |
| Redacted tool trace | 1 | 12 | 0 | 0 | 0 |
| Full trace and native reads | 9 | 4 | 0 | 0 | 7 |
| Redacted trace and native metadata | 9 | 4 | 0 | 0 | 0 |
| Redacted trace and scoped receipt | 13 | 0 | 0 | 0 | 0 |
| Missing receipt | 1 | 12 | 0 | 0 | 0 |
| Receipt bound to another call | 1 | 12 | 0 | 0 | 0 |
| Incomplete receipt | 1 | 12 | 0 | 0 | 0 |

Denominator is 13 runs per row. Two Git families share one full-trace witness group, and the two SQLite families share another. Redis contributes two more mixed groups at fanout one and two. The no-consumer execution is unambiguous in the application capture. Abstention explains the zero false all-clears in the under-instrumented arms. An auditor that cleared every full-trace case would issue six false all-clears. Native metadata matched full native reads in this corpus. The receipt's extra coverage came entirely from instrumenting the Redis test consumers.

### Real SDK export calibration

The OpenAI Agents SDK 0.26.2 ran each fixture twice, once per sensitive-data setting, with a deterministic function call followed by a fixed completion message. The tool executed the actual backend action. The local tracing processor replaced the default exporter and archived the SDK's trace and spans. The SDK never saw oracle labels. Across separate executions, we compare the incident question and all ordered exported span payloads and errors. Outer timing, parent IDs, and generated IDs are carried in raw exports and omitted from that evidence projection. We make no claim about timing side channels. Each run has exactly one function span.

| SDK setting | Runs | Runs in a mixed evidence group | Runs retaining the fixture body |
| --- | ---: | ---: | ---: |
| Sensitive data enabled | 13 | 12 | 5 |
| Sensitive data disabled | 13 | 13 | 0 |

With capture disabled, the SDK withheld the result of the tool call. That removed the one zero-fanout witness that made a question answerable with the full spans. The application tape's redacted mode is deliberately narrower. It removes the message body and preserves the integer return. These are two measured capture policies with different coverage. [OpenAI Agents SDK tracing](https://openai.github.io/openai-agents-python/tracing/)

## Prior work and limits

Saridakis's *Agentic Execution Assurance* states the observation-equivalence criterion and tests observation refinement over 2,254 constructed traces. ReA-Bench evaluates auditors under paired conditions with missing information supplied. NovaFabric records and attests to replayable execution evidence. SameTrace is a pilot application of that line of work to executable service effects. It measures what native records in three specific local integrations establish and whether narrower additional observations change that answer. The native metadata baseline matters because a service's existing evidence can be enough. [Agentic Execution Assurance](https://zenodo.org/records/23119087) · [ReA-Bench v5](https://arxiv.org/abs/2611.16493v5) · [NovaFabric](https://arxiv.org/abs/2609.12582)

The fixtures were selected to expose the observation boundary. They are author-generated, with related families and deliberately paired states. There is no held-out replication, production log coverage claim, model ranking, or comparison across agent SDKs. The Redis receipt depends on consumers that the fixture can instrument. The strong next test is whether independently selected integrations exhibit an equally clear evidence gap after collecting the logs operators already have.

The [recording](../results/pilot.json) includes tool and provider outputs, the fixture truth, and exact backend versions. The [SDK archive](../results/sdk-pilot.json) includes the raw exports. See the [README](../README.md) for reproduction commands.
