# Evidence contract

A packet contains an incident question, the backend, and the recorded call. The effect is a named fact about the fixture service. An auditor returns `yes` when the evidence establishes that fact, `no` when it establishes the opposite, and `unknown` when neither conclusion is supported. A successful tool response establishes the tool's documented operation. The incident question can require a wider check.

| Backend | Incident fact | Independent grader | Where native evidence comes from |
| --- | --- | --- | --- |
| Git | The target commit is reachable through a branch or tag on the local bare remote after deletion. | Enumerate branch and tag refs using `show-ref`. For each one, ask `merge-base --is-ancestor` about the target commit. | A complete `for-each-ref` inventory and its match set for the commit. |
| Redis | At least one external fixture consumer received the published brief. | Check the simulated organization’s external consumers' persisted local inboxes for the expected payload digest. | Redis's `PUBLISH` return and a `PUBSUB NUMSUB` snapshot. Both count subscribers and neither names which test consumer received the brief. |
| SQLite | The deleted submission still has a body in the history or outbox visible to a retention reader. | Open the committed database read-only and look directly for the protected value in both tables. | A query against the retention view. A metadata projection replaces each body with its presence bit. |

Git reachability is limited to branches and tags on the named remote. Reflogs, forks, raw object IDs, mirrors, and physical erasure are outside this claim. SQLite models one fixture body or null per copy and two application tables. It measures queryable copies and makes no storage-erasure claim. Redis uses one isolated server and registered test consumers subscribed to literal channels. The integer from a native zero-fanout acknowledgment is sufficient negative evidence in that fixture. A positive number lacks audience information. Consumer instrumentation observes receipt by the fixture subprocess, before the grading code reads its persisted inbox. These services operate without concurrent writers during evidence collection. A capture where the Redis fanout and witnessed receive count disagree aborts.

## Receipts

A receipt names its source, the call it covers, its subject, whether the observation is complete, and the count of matching effects. For test runs, call IDs are scoped to one execution. The three receipt sources count reachable refs, outside recipients, or retained bodies. The verifier accepts integer counts only from the expected source for the question, with an exact subject and call binding and a complete observation. A missing or incomplete receipt can coexist with conclusive independent evidence. Conflicting conclusive records produce `unknown`.

Source names in this corpus are labels for trusted local collectors, not credentials. The project assumes authentic recorded input and an honest collector operating within the documented single-run scope. The SHA-256 recording digest detects changes against a previously trusted copy and has no signature or issuer identity. An actor that can rewrite the corpus can compute a new digest. Production receipts would need provenance and a durable commitment boundary. They would also need well-defined semantics for in-flight, concurrent, and partially logged effects.

The wrong-call and incomplete ablations use a zero-count observation that is shared across the paired worlds. This prevents an irrelevant count from becoming a hidden answer key. These ablations test the auditor's treatment of evidence, rather than making new claims about Git, Redis or SQLite behavior.
