"""Versioned, JSON-compatible state snapshots for deterministic restarts."""

from dataclasses import dataclass
from typing import Mapping

from .core import AgentContext


@dataclass(frozen=True)
class AgentSnapshot:
    agent: str
    context: AgentContext
    version: int = 1

    def __post_init__(self) -> None:
        if not isinstance(self.agent, str) or not self.agent:
            raise ValueError("agent must be a non-empty string")
        if not isinstance(self.context, AgentContext):
            raise TypeError("context must be an AgentContext")
        if type(self.version) is not int or self.version != 1:
            raise ValueError("unsupported snapshot version")

    def to_dict(self) -> dict[str, str | int]:
        return {
            "version": self.version,
            "agent": self.agent,
            "state": self.context.state,
            "steps_in_state": self.context.steps_in_state,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> "AgentSnapshot":
        if not isinstance(data, Mapping):
            raise TypeError("snapshot must be a mapping")
        if set(data) != {"version", "agent", "state", "steps_in_state"}:
            raise ValueError("snapshot fields do not match version 1")
        return cls(
            agent=data["agent"],
            context=AgentContext(data["state"], data["steps_in_state"]),
            version=data["version"],
        )
