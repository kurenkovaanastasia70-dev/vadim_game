"""Small, reproducible metrics over a recorded decision trace."""

from collections import Counter
from dataclasses import dataclass
from typing import Iterable

from .debugger import StepEvent


@dataclass(frozen=True)
class AgentMetrics:
    steps: int
    transitions: int
    steps_by_state: dict[str, int]
    decisions_by_reason: dict[str, int]
    intents: dict[str, int]
    reversals: int

    def to_dict(self) -> dict[str, object]:
        return {
            "steps": self.steps,
            "transitions": self.transitions,
            "steps_by_state": dict(self.steps_by_state),
            "decisions_by_reason": dict(self.decisions_by_reason),
            "intents": dict(self.intents),
            "reversals": self.reversals,
        }


def summarize_trace(steps: Iterable[StepEvent]) -> AgentMetrics:
    """Count decisions and immediate A→B→A reversals in the supplied trace."""

    trace = tuple(steps)
    if any(not isinstance(item, StepEvent) for item in trace):
        raise TypeError("steps must contain only StepEvent objects")
    transitions = [step for step in trace if step.before.state != step.after.state]
    reversals = sum(
        a.before.state == b.after.state and a.after.state == b.before.state
        for a, b in zip(transitions, transitions[1:])
        if a.agent == b.agent
    )
    return AgentMetrics(
        steps=len(trace),
        transitions=len(transitions),
        steps_by_state=dict(sorted(Counter(step.before.state for step in trace).items())),
        decisions_by_reason=dict(sorted(Counter(step.decision.reason for step in trace).items())),
        intents=dict(sorted(Counter(step.decision.intent for step in trace).items())),
        reversals=reversals,
    )


def summarize_by_agent(steps: Iterable[StepEvent]) -> dict[str, AgentMetrics]:
    """Keep counts separate when one debugger records several agents."""

    grouped: dict[str, list[StepEvent]] = {}
    for step in steps:
        if not isinstance(step, StepEvent):
            raise TypeError("steps must contain only StepEvent objects")
        grouped.setdefault(step.agent, []).append(step)
    return {agent: summarize_trace(grouped[agent]) for agent in sorted(grouped)}
