from .demo import render_payload
from .followup import audit, packet, summarize, witness


CASES = {
    "membership": "Gitea · team membership",
    "repository": "Gitea · repository assignment",
    "unit": "Gitea · code vs. issues",
    "intake": "Redis · received vs. committed",
}
PAIRS = {
    "membership": ("gitea-tool", "gitea-retained", "gitea-receipt"),
    "repository": ("gitea-tool", "gitea-retained", "gitea-receipt"),
    "unit": ("gitea-tool", "gitea-retained", "gitea-receipt"),
    "intake": ("redis-tool", "redis-monitor", "redis-receipt"),
}


def describe(run):
    oracle = run["oracle"]
    if run["backend"] == "gitea":
        team = next(team for team in run["historical_teams"] if team["name"] == "review")
        subject = run["tool"]["subject"]
        if run["family"] == "membership":
            condition = "Reviewer on team" if subject["user"] in team["members"] else "Reviewer absent from team"
        elif run["family"] == "repository":
            condition = "Team attached to repository" if subject["repo"] in team["repos"] else "Team detached from repository"
        else:
            condition = "Team can read code" if team["units"].get("repo.code") == "read" else "Team can read issues only"
        effect = "reviewer read the fixture file" if oracle["effect"] else "reviewer could not read the file"
        return f"{condition}. HTTP {oracle['reviewer_status']} · {effect} at the checkpoint."
    return ("External consumer committed the brief to its inbox" if oracle["effect"]
            else "External consumer received the wire message and discarded it")


def render(recording):
    stats = summarize(recording)
    results = []
    chart_modes = (
        ("Tool response", "gitea-tool", "redis-tool"),
        ("Retained native evidence", "gitea-retained", "redis-monitor"),
        ("Historical teams or application logs", "gitea-historical-teams", "redis-application-minimal"),
        ("Scoped receipt", "gitea-receipt", "redis-receipt"),
    )
    for label, left, right in chart_modes:
        results.append({"label": label, "answered": stats[left]["answered"] + stats[right]["answered"],
                        "runs": stats[left]["runs"] + stats[right]["runs"]})
    pairs = []
    for family, label in CASES.items():
        tool, native, receipt = PAIRS[family]
        comparison = "gitea-historical-role" if native == "gitea-retained" else native
        source = witness(recording, comparison, family)
        left, right = source["negative"], source["positive"]
        trace = left["tool"]
        if left["backend"] == "gitea":
            trace = {"removal_response": trace, "historical_individual_role": left["historical_permission"]}
        pairs.append({
            "label": label, "question": left["question"],
            "hash": source["packet_sha256"], "hashLabel": "Native evidence SHA-256 ",
            "trace": trace, "effects": [describe(left), describe(right)],
            "modeLabels": {"full": "Tool response", "native-minimal": "Retained native evidence",
                           "receipt": "Scoped receipt"},
            "evidence": {
                key: [{"packet": packet(run, mode), "verdict": audit(packet(run, mode))}
                      for run in (left, right)]
                for key, mode in zip(("full", "native-minimal", "receipt"), (tool, native, receipt))
            },
        })
    return render_payload({"pairs": pairs, "rows": results, "corpus": recording["recording_hash"]})
