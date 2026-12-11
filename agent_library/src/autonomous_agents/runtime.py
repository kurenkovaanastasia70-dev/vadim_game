"""The one-step decision loop shared by games and other applications."""

from typing import Protocol

from .core import AgentContext, Decision, Observation, StepResult


class Policy(Protocol):
    def decide(self, context: AgentContext, observation: Observation) -> Decision: ...


class AgentRuntime:
    def __init__(self, policy: Policy, context: AgentContext):
        self.policy = policy
        self.context = context

    def step(self, observation: Observation) -> StepResult:
        if not isinstance(observation, Observation):
            raise TypeError("observation must be an Observation")
        elapsed = AgentContext(self.context.state, self.context.steps_in_state + 1)
        decision = self.policy.decide(elapsed, observation)
        if not isinstance(decision, Decision):
            raise TypeError("policy must return a Decision")
        if not all(isinstance(value, str) and value for value in (decision.state, decision.intent, decision.reason)):
            raise ValueError("decision fields must be non-empty strings")
        self.context = AgentContext(decision.state, 0 if decision.state != elapsed.state else elapsed.steps_in_state)
        return StepResult(self.context, decision)
