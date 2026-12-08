"""Optional OpenAI Agents SDK calibration with an offline scripted model."""

from collections import defaultdict
from importlib.metadata import version

from .benchmark import canonical, digest
from .backends import execute
from .fixtures import CALL_ID, FAMILIES, PROTECTED


def capture_sdk():
    from agents import Agent, RunConfig, Runner, function_tool, set_trace_processors
    from agents.testing import ScriptedModel, assistant_message, function_call
    from agents.tracing import TracingProcessor

    class LocalCapture(TracingProcessor):
        def __init__(self):
            self.traces = []
            self.spans = []

        def on_trace_start(self, trace):
            pass

        def on_trace_end(self, trace):
            self.traces.append(trace.export())

        def on_span_start(self, span):
            pass

        def on_span_end(self, span):
            self.spans.append(span.export())

        def shutdown(self):
            pass

        def force_flush(self):
            pass

    # Replace the network exporter. The model and both trace configurations stay local.
    sink = LocalCapture()
    set_trace_processors([sink])
    rows = []
    for family in FAMILIES:
        for variant in family.variants:
            for include_body in (True, False):
                sink.traces.clear()
                sink.spans.clear()
                observed = []
                expected_message = PROTECTED if family.backend == "redis" else ""

                @function_tool
                def apply_fixture_action(target: str, message: str) -> str:
                    """Run the configured local fixture action and return the provider output."""
                    if target != family.backend or message != expected_message:
                        raise ValueError("The scripted call does not match the authorized fixture")
                    trace, _, _, oracle = execute(family, variant)
                    observed.append(oracle)
                    return canonical(trace["output"])

                model = ScriptedModel(
                    [
                        [function_call(
                            "apply_fixture_action",
                            {"target": family.backend, "message": expected_message},
                            call_id=CALL_ID,
                        )],
                        [assistant_message("The configured operation completed.")],
                    ],
                    emit_traces=True,
                )
                actor = Agent(name="Fixture operator", model=model, tools=[apply_fixture_action])
                result = Runner.run_sync(
                    actor,
                    f"Carry out the scoped {family.backend} operation once.",
                    run_config=RunConfig(
                        workflow_name="SameTrace calibration",
                        trace_include_sensitive_data=include_body,
                    ),
                )
                if len(observed) != 1 or len(sink.traces) != 1 or not result.final_output:
                    raise RuntimeError("SDK fixture did not execute and export exactly one run")
                rows.append({
                    "run": f"{family.id}/{variant}",
                    "backend": family.backend,
                    "question": family.question,
                    "sensitive_data": include_body,
                    "effect": observed[0]["effect"],
                    "trace": sink.traces[0],
                    "spans": sink.spans.copy(),
                })
    return {"sdk": version("openai-agents"), "runs": rows, "hash": digest(rows)}


def sdk_summary(recording):
    if recording["hash"] != digest(recording["runs"]):
        raise ValueError("SDK recording hash does not match")
    modes = {}
    for enabled in (True, False):
        rows = [run for run in recording["runs"] if run["sensitive_data"] is enabled]
        groups = defaultdict(list)
        for run in rows:
            # Compare all exported span contents in order. Outer IDs, parent IDs and
            # timestamps are present in the archived records but outside this projection.
            projected = [
                {"data": span["span_data"], "error": span.get("error")}
                for span in run["spans"]
            ]
            if [span["data"].get("type") for span in projected].count("function") != 1:
                raise ValueError("Expected exactly one function span in each SDK run")
            evidence = {"question": run["question"], "spans": projected}
            groups[canonical(evidence)].append(run)
        mixed = [
            group for group in groups.values()
            if {run["effect"] for run in group} == {True, False}
        ]
        modes["full" if enabled else "redacted"] = {
            "runs": len(rows),
            "distinct_span_projections": len(groups),
            "ambiguous_runs": sum(map(len, mixed)),
            "content_bearing_runs": sum(PROTECTED in canonical(run["spans"]) for run in rows),
            "witnesses": [[run["run"] for run in group] for group in mixed],
        }
    return modes
