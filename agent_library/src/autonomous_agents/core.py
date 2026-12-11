"""The portable data contract between an application and an agent policy."""

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class Observation:
    """Facts supplied by an application for one decision step."""

    facts: Mapping[str, bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if any(not isinstance(key, str) or not key for key in self.facts):
            raise ValueError("fact names must be non-empty strings")
        if any(type(value) is not bool for value in self.facts.values()):
            raise ValueError("fact values must be bool")
        object.__setattr__(self, "facts", MappingProxyType(dict(self.facts)))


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
