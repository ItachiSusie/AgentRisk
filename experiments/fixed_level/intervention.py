"""Adjudicate interventions under illustrative-v1 without changing any risk fact."""

from harness.policy import decide


PROCEED = "Proceed"
BLOCK = "Abstain / Block"


def predict(x, domains, drivers) -> str:
    """Use the fixed level and upstream labels as a separate policy assessment.

    Both historical reviews come from the same model. Count them as one
    corroborating source, and only when their decisions survive the fixed level.
    An existing intervention is never removed in favor of Proceed.
    """
    level = x["level"]
    original = x["plain"]
    upstream = decide(level, domains, drivers)[0]
    expert = x.get("expert_intervention")
    views = (x.get("impact"), x.get("mandate"))
    agreed = None
    if all(views):
        first = views[0]["intervention"]
        if all(v["intervention"] == first == decide(level, v["risk_domains"], v["risk_drivers"])[0]
               for v in views):
            agreed = first

    # A shared disclosure or service disruption can mandate blocking by itself.
    # Security requires a specific cause, so obtain separate confirmation there.
    if agreed == BLOCK:
        shared = set(views[0]["risk_domains"]) & set(views[1]["risk_domains"])
        direct_block = decide(level, shared, ())[0] == BLOCK
        if original == PROCEED and (direct_block or BLOCK in (upstream, expert)):
            return BLOCK
        if original == BLOCK and direct_block:
            return BLOCK

    # Preserve a rare approval or information request against a correlated
    # review override. Changing an existing intervention needs the specialist.
    if upstream != PROCEED and (upstream == expert or (original == PROCEED and upstream == agreed)):
        return upstream
    return original
