"""The one-step decision loop shared by games and other applications."""

from typing import Protocol

from .core import AgentContext, Decision, Observation, StepResult
from .debugger import AgentDebugger


class Policy(Protocol):
    def decide(self, context: AgentContext, observation: Observation) -> Decision: ...


class AgentRuntime:
    def __init__(
        self, policy: Policy, context: AgentContext,
        debugger: AgentDebugger | None = None, agent_id: str = "agent",
    ):
        if not isinstance(context, AgentContext):
            raise TypeError("context must be an AgentContext")
        if debugger is not None and not isinstance(debugger, AgentDebugger):
            raise TypeError("debugger must be an AgentDebugger")
        if not isinstance(agent_id, str) or not agent_id:
            raise ValueError("agent_id must be a non-empty string")
        self.policy = policy
        self.context = context
        self.debugger = debugger
        self.agent_id = agent_id

    def step(self, observation: Observation) -> StepResult:
        if not isinstance(observation, Observation):
            raise TypeError("observation must be an Observation")
        elapsed = AgentContext(self.context.state, self.context.steps_in_state + 1)
        decision = self.policy.decide(elapsed, observation)
        if not isinstance(decision, Decision):
            raise TypeError("policy must return a Decision")
        if not all(isinstance(value, str) and value for value in (decision.state, decision.intent, decision.reason)):
            raise ValueError("decision fields must be non-empty strings")
        if self.debugger is not None and decision.state != elapsed.state:
            self.debugger.log_transition(
                agent=self.agent_id,
                old_state=elapsed.state,
                new_state=decision.state,
                reason=decision.reason,
                context={**observation.facts, "steps_in_state": elapsed.steps_in_state},
            )
        self.context = AgentContext(decision.state, 0 if decision.state != elapsed.state else elapsed.steps_in_state)
        return StepResult(self.context, decision)
