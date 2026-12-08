# Gitea model prompt ablation

This secondary experiment was specified after running the full-contract model study. It tests one question: does providing the full effect-evidence contract change an auditor's answer compared with giving the provider's API descriptions and a general requirement to abstain when evidence is insufficient?

Use the archived Gitea packets for the historical individual role, historical team graph, in-time receipt, and late receipt. Reuse the exact packet values, model names, schema, medium effort, isolation, and two passes per model from the full-contract study. Change only the instructional text before the same packet. The shorter prompt gives the ordinary collaborator API interpretation from the docs and identifies the recorded team fields. It specifies the trust assumption for a complete scoped receipt. It leaves the auditor to reason about individual versus team permissions, what a repository unit implies for file access, and the relevance of the receipt's phase. Freeze the prompt before the secondary model calls.

Use the same archived oracle and regrade offline. Report the results side by side for matching evidence modes and keep rejected trials. Report whether individual-role packets that are empirically indistinguishable receive a decisive answer. Report controls misstated as unknown separately. This is an exploratory prompt ablation on the selected Gitea cases. The responses are paired within packet. Repeats do not expand incident coverage.

## Completeness control

The API-description arm produced abstentions on team snapshots that contained no code-granting path. Freeze a final control using only the four distinct historical-team packets. Insert one sentence into the API-description prompt stating that the checkpoint team inventory covers every remaining authorization path in this fixture. Keep the packet bytes, all other instructions, models, effort, schema, and two-pass design fixed. This control tests whether explicitly establishing completeness changes negative verdicts. Report any effect on positive and negative cases separately. This is a targeted follow-up to the observed abstention pattern.
