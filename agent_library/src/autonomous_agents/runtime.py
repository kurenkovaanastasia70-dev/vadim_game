"""The one-step decision loop shared by games and other applications."""

from typing import Protocol

from .core import AgentContext, Decision, Observation, StepResult
from .debugger import AgentDebugger
from .snapshot import AgentSnapshot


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

    def snapshot(self) -> AgentSnapshot:
        return AgentSnapshot(self.agent_id, self.context)

    def restore(self, snapshot: AgentSnapshot) -> None:
        if not isinstance(snapshot, AgentSnapshot):
            raise TypeError("snapshot must be an AgentSnapshot")
        if snapshot.agent != self.agent_id:
            raise ValueError("snapshot belongs to another agent")
        self.context = snapshot.context

    def step(self, observation: Observation) -> StepResult:
        if not isinstance(observation, Observation):
            raise TypeError("observation must be an Observation")
        before = self.context
        elapsed = AgentContext(before.state, before.steps_in_state + 1)
        decision = self.policy.decide(elapsed, observation)
        if not isinstance(decision, Decision):
            raise TypeError("policy must return a Decision")
        if not all(isinstance(value, str) and value for value in (decision.state, decision.intent, decision.reason)):
            raise ValueError("decision fields must be non-empty strings")
        next_context = AgentContext(decision.state, 0 if decision.state != elapsed.state else elapsed.steps_in_state)
        if self.debugger is not None:
            self.debugger.record_step(
                agent=self.agent_id, before=before, observation=observation,
                decision=decision, after=next_context,
            )
        self.context = next_context
        return StepResult(self.context, decision)
