"""Application-independent history of agent state changes."""

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Mapping


DebugValue = str | int | float | bool | None


@dataclass(frozen=True)
class TransitionEvent:
    sequence: int
    agent: str
    old_state: str
    new_state: str
    reason: str
    context: Mapping[str, DebugValue]


class AgentDebugger:
    """Record actual transition reasons for a UI or a headless consumer."""

    def __init__(self, max_events: int = 1000):
        if type(max_events) is not int or max_events < 1:
            raise ValueError("max_events must be a positive integer")
        self.max_events = max_events
        self._events: list[TransitionEvent] = []
        self._next_sequence = 1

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
        event = TransitionEvent(
            self._next_sequence, agent, old_state, new_state, reason,
            MappingProxyType(dict(context)),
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
