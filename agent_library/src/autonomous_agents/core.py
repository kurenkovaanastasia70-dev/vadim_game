"""The portable data contract between an application and an agent policy."""

from dataclasses import dataclass, field
from math import isfinite
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class ActionOutcome:
    """Result of the previous intent, reported by the application."""

    intent: str
    succeeded: bool
    reason: str

    def __post_init__(self) -> None:
        if not isinstance(self.intent, str) or not self.intent:
            raise ValueError("intent must be a non-empty string")
        if type(self.succeeded) is not bool:
            raise ValueError("succeeded must be bool")
        if not isinstance(self.reason, str) or not self.reason:
            raise ValueError("reason must be a non-empty string")


@dataclass(frozen=True)
class Observation:
    """Facts supplied by an application for one decision step."""

    facts: Mapping[str, bool] = field(default_factory=dict)
    values: Mapping[str, int | float] = field(default_factory=dict)
    outcome: ActionOutcome | None = None

    def __post_init__(self) -> None:
        if any(not isinstance(key, str) or not key for key in self.facts):
            raise ValueError("fact names must be non-empty strings")
        if any(type(value) is not bool for value in self.facts.values()):
            raise ValueError("fact values must be bool")
        if any(not isinstance(key, str) or not key for key in self.values):
            raise ValueError("value names must be non-empty strings")
        if any(type(value) not in (int, float) or not isfinite(value) for value in self.values.values()):
            raise ValueError("numeric values must be finite int or float values")
        if self.outcome is not None and not isinstance(self.outcome, ActionOutcome):
            raise TypeError("outcome must be an ActionOutcome or None")
        object.__setattr__(self, "facts", MappingProxyType(dict(self.facts)))
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))


@dataclass(frozen=True)
class AgentContext:
    """The state and time accumulated before the next step."""

    state: str
    steps_in_state: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.state, str) or not self.state:
            raise ValueError("state must be a non-empty string")
        if type(self.steps_in_state) is not int or self.steps_in_state < 0:
            raise ValueError("steps_in_state must be a non-negative integer")


@dataclass(frozen=True)
class Decision:
    """An intention; the application remains responsible for executing it."""

    state: str
    intent: str
    reason: str


@dataclass(frozen=True)
class StepResult:
    """Decision and next context returned by one runtime step."""

    context: AgentContext
    decision: Decision
