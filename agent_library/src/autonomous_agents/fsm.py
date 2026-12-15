"""Deterministic, ordered state-transition rules inspired by the game's FSM."""

from dataclasses import dataclass
from dataclasses import field
from math import isfinite
from types import MappingProxyType
from typing import Iterable, Mapping

from .core import AgentContext, Decision, Observation


@dataclass(frozen=True)
class NumberCondition:
    """Compare a numeric observation with a fixed threshold."""

    operator: str
    threshold: int | float

    def __post_init__(self) -> None:
        if self.operator not in ("lt", "lte", "gt", "gte", "eq"):
            raise ValueError("operator must be lt, lte, gt, gte, or eq")
        if type(self.threshold) not in (int, float) or not isfinite(self.threshold):
            raise ValueError("threshold must be a finite number")

    def matches(self, value: int | float) -> bool:
        if self.operator == "lt":
            return value < self.threshold
        if self.operator == "lte":
            return value <= self.threshold
        if self.operator == "gt":
            return value > self.threshold
        if self.operator == "gte":
            return value >= self.threshold
        return value == self.threshold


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
    number_conditions: Mapping[str, NumberCondition] = field(default_factory=dict)
    outcome_succeeded: bool | None = None
    outcome_intent: str | None = None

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
        if any(not isinstance(key, str) or not key for key in self.number_conditions):
            raise ValueError("numeric condition names must be non-empty strings")
        if any(not isinstance(value, NumberCondition) for value in self.number_conditions.values()):
            raise TypeError("numeric conditions must be NumberCondition objects")
        if self.outcome_succeeded is not None and type(self.outcome_succeeded) is not bool:
            raise ValueError("outcome_succeeded must be bool or None")
        if self.outcome_intent is not None and (not isinstance(self.outcome_intent, str) or not self.outcome_intent):
            raise ValueError("outcome_intent must be a non-empty string or None")
        object.__setattr__(self, "all_facts", MappingProxyType(dict(self.all_facts)))
        object.__setattr__(self, "number_conditions", MappingProxyType(dict(self.number_conditions)))

    def matches(self, context: AgentContext, observation: Observation) -> bool:
        if context.state != self.source or context.steps_in_state < self.after_steps:
            return False
        if self.fact is not None and observation.facts.get(self.fact) is not self.expected:
            return False
        if not all(observation.facts.get(name) is expected for name, expected in self.all_facts.items()):
            return False
        if not all(
            name in observation.values and condition.matches(observation.values[name])
            for name, condition in self.number_conditions.items()
        ):
            return False
        if self.outcome_succeeded is not None or self.outcome_intent is not None:
            if observation.outcome is None:
                return False
            if self.outcome_succeeded is not None and observation.outcome.succeeded is not self.outcome_succeeded:
                return False
            if self.outcome_intent is not None and observation.outcome.intent != self.outcome_intent:
                return False
        return True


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
