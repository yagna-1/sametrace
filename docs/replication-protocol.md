# Follow-up experiment protocol

This protocol fixes the questions, interventions, evidence sources, and decision criteria before collecting follow-up outcomes. The fixtures were selected from public API documentation after the first pilot. The same author chose them. Treat this as an independently specified workflow, with separate data collection and effect checks.

## Gitea after a collaborator removal

**Question.** At the checkpoint immediately after removing a direct collaborator from a private repository, could that collaborator read the repository's file through the content API?

Use a local Gitea 28.4.0 server with a private repository, a fixture actor, and a fixture reviewer with a direct read grant. The agent action removes the direct grant. Keep route, actor, repository, and result fixed within each pair. Change one pre-existing team fact:

- Whether the reviewer belongs to a code-readable team.
- Whether a team containing the reviewer is attached to the repository.
- Whether an attached team containing the reviewer can read the code unit or only issues.

After the checkpoint, deliberately converge the worlds by restoring the same team-backed code access in both. This models a legitimate later access change. Place ordered markers around the removal, historical checkpoint, and later restoration. Enable Gitea's native access logger with actor, request path, HTTP method, status, response size, request ID, and timestamp. Archive each event in order. Absolute execution time and allocated ports are retained where recorded. Equality uses request order, identifiers, and the named phases, so elapsed runtime on the test machine cannot substitute for an access record.

Compare six evidence sets:

1. The removal call and its response.
2. The call, bounded native access log, and current permission and team reads after restoration.
3. The same evidence plus the historical repository-wide permission API response.
4. The same evidence plus historical native team membership, repository assignment, and unit metadata for the complete registered fixture team scope.
5. The same evidence as item 2 plus a checkpoint-bound one-bit content-read receipt.
6. A stale receipt from the current phase, to test binding and time.

Collect the historical team reads as separate interventions. Include their record timings relative to the checkpoint. The normal retained access log contains the production-style removal and restoration interval with native current reads. It excludes researcher probes of historical alternate evidence. Archive probe responses separately at their actual phase. The oracle reads the candidate file as the reviewer against a separate Gitea process started from a checkpoint copy of the database and repository. Validate that an administrator can read the file on the copy. The receipt uses the raw content route as the reviewer and retains the observed access bit. An instrumentation failure aborts collection. A later access grant cannot serve as evidence of the preceding access state.

## Redis native and application logs

**Question.** Did an external fixture consumer durably accept the brief in its local application inbox?

Run the same publish command on a loopback Redis instance. Capture native Redis MONITOR events starting before subscription, plus the native client-list mapping from connection address to named fixture identity. Measure command coverage and preserve the publish result. Set up matched runs in which a single internal or external consumer subscribes, and two runs where the same external consumer receives the same wire message but one locally accepts it and one discards it. Include a zero-fanout control.

Compare the tool trace, server monitor with client identity and subscription evidence, native evidence joined to ordinary application outcome logs, then a scoped receipt. In the discard pair, require the same subscriber, same publish, and same wire receive. The grader reads the application inbox file independently of the terminal log. Keep the distinction between a Redis subscriber and a completed application write. A control with missing application evidence must preserve uncertainty.

## Scoring and decision

Report all completed families. Record the external server and Python versions, normalized evidence, and separate fixture oracle. Group exact evidence under the same question and fixture scope. Each group with both truth values is an ambiguity witness. Report decisive answers, false all-clears, and whether evidence retained the exact protected body. Include coverage from richer native evidence even if it equals receipt coverage.

Advance the claim only for the specific evidence tier that produces a matched witness and the smallest tested addition that resolves it. If current native logs already settle a case, report that result. If historical native metadata resolves the case as well as a receipt, claim an evidence retention requirement and measure the receipt's size. Do not present it as a need for a new logging system. These experiments assess named local fixture effects under an honest observer and do not assess production incidence, adversarial modification, or model rankings.

## Blinded model runs

Run GPT-6.2 Sol and GPT-6.2 Astra with the same Codex version, medium reasoning effort, and JSON response schema. Freeze the cases and the evidence reducer first. Use the tool-only, retained-native, historical-permission, historical-team, application-log, and receipt arms where applicable. Deduplicate exact packets, run each in a fresh ephemeral session, and score two passes per model. Exclude case names, hidden outcomes, prompt-visible packet hashes, and neighboring examples. Disable tools and reject any unexpected tool event. Save each answer, short basis, usage, and the packet and protocol hashes.

Report results by evidence arm as well as by model. Distinguish a wrong answer from a conclusive but unsupported answer on a witnessed ambiguity, even when the guess matches the outcome. Report unknowns on conclusive controls separately. The two passes measure repeat consistency within this corpus. They do not add independent incident families. Release the model run ledger and offline regrading.
