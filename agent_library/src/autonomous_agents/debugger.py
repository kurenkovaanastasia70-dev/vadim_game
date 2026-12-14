"""Application-independent history of agent state changes."""

from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType
from typing import Mapping

from .core import ActionOutcome, AgentContext, Decision, Observation


DebugValue = str | int | float | bool | None


def _clean_context(context: Mapping[str, DebugValue] | None) -> Mapping[str, DebugValue]:
    if context is None:
        context = {}
    if not isinstance(context, Mapping):
        raise TypeError("context must be a mapping")
    if any(not isinstance(key, str) or not key for key in context):
        raise ValueError("context keys must be non-empty strings")
    if any(
        type(value) not in (str, int, float, bool, type(None))
        or (type(value) is float and not isfinite(value))
        for value in context.values()
    ):
        raise ValueError("context values must be simple JSON-compatible values")
    return MappingProxyType(dict(context))


@dataclass(frozen=True)
class TransitionEvent:
    sequence: int
    agent: str
    old_state: str
    new_state: str
    reason: str
    context: Mapping[str, DebugValue]


@dataclass(frozen=True)
class StepEvent:
    """One actual policy decision, including steps without a transition."""

    sequence: int
    agent: str
    before: AgentContext
    observation: Mapping[str, bool]
    decision: Decision
    after: AgentContext
    values: Mapping[str, int | float] = field(default_factory=lambda: MappingProxyType({}))
    outcome: ActionOutcome | None = None


@dataclass(frozen=True)
class AgentEvent:
    """An application event such as action_failed or sensor_disconnected."""

    sequence: int
    agent: str
    name: str
    context: Mapping[str, DebugValue]


class AgentDebugger:
    """Record actual transition reasons for a UI or a headless consumer."""

    def __init__(self, max_events: int = 1000):
        if type(max_events) is not int or max_events < 1:
            raise ValueError("max_events must be a positive integer")
        self.max_events = max_events
        self._events: list[TransitionEvent] = []
        self._next_sequence = 1
        self._steps: list[StepEvent] = []
        self._next_step_sequence = 1
        self._logs: list[AgentEvent] = []
        self._next_log_sequence = 1

    def log_event(
        self, *, agent: str, name: str,
        context: Mapping[str, DebugValue] | None = None,
    ) -> AgentEvent:
        if not isinstance(agent, str) or not agent:
            raise ValueError("agent must be a non-empty string")
        if not isinstance(name, str) or not name:
            raise ValueError("event name must be a non-empty string")
        event = AgentEvent(self._next_log_sequence, agent, name, _clean_context(context))
        self._next_log_sequence += 1
        self._logs.append(event)
        if len(self._logs) > self.max_events:
            del self._logs[0]
        return event

    def logs(self, agent: str | None = None) -> tuple[AgentEvent, ...]:
        return tuple(event for event in self._logs if agent is None or event.agent == agent)

    def record_step(
        self, *, agent: str, before: AgentContext, observation: Observation,
        decision: Decision, after: AgentContext,
    ) -> StepEvent:
        if not isinstance(agent, str) or not agent:
            raise ValueError("agent must be a non-empty string")
        if not isinstance(before, AgentContext) or not isinstance(after, AgentContext):
            raise TypeError("before and after must be AgentContext objects")
        if not isinstance(observation, Observation) or not isinstance(decision, Decision):
            raise TypeError("observation and decision must use library types")
        if decision.state != after.state:
            raise ValueError("decision and next context disagree")
        entry = StepEvent(
            self._next_step_sequence, agent, before,
            MappingProxyType(dict(observation.facts)), decision, after,
            MappingProxyType(dict(observation.values)), observation.outcome,
        )
        if after.state != before.state:
            self.log_transition(
                agent=agent, old_state=before.state, new_state=after.state,
                reason=decision.reason,
                context={**observation.facts, **observation.values,
                         "steps_in_state": before.steps_in_state + 1},
            )
        self._next_step_sequence += 1
        self._steps.append(entry)
        if len(self._steps) > self.max_events:
            del self._steps[0]
        return entry

    def steps(self, agent: str | None = None) -> tuple[StepEvent, ...]:
        return tuple(step for step in self._steps if agent is None or step.agent == agent)

    def log_transition(
        self,
        *,
        agent: str,
        old_state: str,
        new_state: str,
        reason: str,
        context: Mapping[str, DebugValue] | None = None,
    ) -> TransitionEvent:
        for label, value in (("agent", agent), ("old_state", old_state),
                             ("new_state", new_state), ("reason", reason)):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{label} must be a non-empty string")
        event = TransitionEvent(
            self._next_sequence, agent, old_state, new_state, reason,
            _clean_context(context),
        )
        self._next_sequence += 1
        self._events.append(event)
        if len(self._events) > self.max_events:
            del self._events[0]
        return event

    def events(self, agent: str | None = None) -> tuple[TransitionEvent, ...]:
        return tuple(event for event in self._events if agent is None or event.agent == agent)

    def latest_state(self, agent: str) -> str | None:
        for event in reversed(self._events):
            if event.agent == agent:
                return event.new_state
        return None
