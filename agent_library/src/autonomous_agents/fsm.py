"""Deterministic, ordered state-transition rules inspired by the game's FSM."""

from dataclasses import dataclass
from dataclasses import field
from types import MappingProxyType
from typing import Iterable, Mapping

from .core import AgentContext, Decision, Observation


@dataclass(frozen=True)
class Rule:
    source: str
    target: str
    intent: str
    reason: str
    fact: str | None = None
    expected: bool = True
    after_steps: int = 0
    all_facts: Mapping[str, bool] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for value in (self.source, self.target, self.intent, self.reason):
            if not isinstance(value, str) or not value:
                raise ValueError("rule names and labels must be non-empty strings")
        if self.fact is not None and (not isinstance(self.fact, str) or not self.fact):
            raise ValueError("fact must be a non-empty string or None")
        if type(self.expected) is not bool:
            raise ValueError("expected must be bool")
        if type(self.after_steps) is not int or self.after_steps < 0:
            raise ValueError("after_steps must be a non-negative integer")
        if any(not isinstance(key, str) or not key for key in self.all_facts):
            raise ValueError("condition names must be non-empty strings")
        if any(type(value) is not bool for value in self.all_facts.values()):
            raise ValueError("condition values must be bool")
        object.__setattr__(self, "all_facts", MappingProxyType(dict(self.all_facts)))

    def matches(self, context: AgentContext, observation: Observation) -> bool:
        if context.state != self.source or context.steps_in_state < self.after_steps:
            return False
        if self.fact is not None and observation.facts.get(self.fact) is not self.expected:
            return False
        return all(observation.facts.get(name) is expected for name, expected in self.all_facts.items())


class RulePolicy:
    """Use the first matching rule; never perform application side effects."""

    def __init__(self, rules: Iterable[Rule], initial_state: str):
        self.rules = tuple(rules)
        if not isinstance(initial_state, str) or not initial_state:
            raise ValueError("initial_state must be a non-empty string")
        if any(not isinstance(rule, Rule) for rule in self.rules):
            raise TypeError("rules must contain only Rule objects")
        self.states = frozenset({initial_state} | {state for rule in self.rules for state in (rule.source, rule.target)})

    def decide(self, context: AgentContext, observation: Observation) -> Decision:
        if context.state not in self.states:
            raise ValueError(f"unknown state: {context.state}")
        for rule in self.rules:
            if rule.matches(context, observation):
                return Decision(rule.target, rule.intent, rule.reason)
        return Decision(context.state, "wait", "no_rule")
