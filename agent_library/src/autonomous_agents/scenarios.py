"""Repeatable, application-independent policy checks and comparisons."""

from dataclasses import dataclass

from .core import AgentContext, Observation, StepResult
from .debugger import AgentDebugger, StepEvent, TransitionEvent
from .runtime import AgentRuntime, Policy


@dataclass(frozen=True)
class Expectation:
    state: str | None = None
    intent: str | None = None
    reason: str | None = None
    steps_in_state: int | None = None

    def __post_init__(self) -> None:
        for value in (self.state, self.intent, self.reason):
            if value is not None and (not isinstance(value, str) or not value):
                raise ValueError("expected labels must be non-empty strings or None")
        if self.steps_in_state is not None and (
            type(self.steps_in_state) is not int or self.steps_in_state < 0
        ):
            raise ValueError("expected steps must be a non-negative integer or None")

    def mismatches(self, result: StepResult) -> tuple[str, ...]:
        actual = {
            "state": result.context.state,
            "intent": result.decision.intent,
            "reason": result.decision.reason,
            "steps_in_state": result.context.steps_in_state,
        }
        return tuple(
            f"{name}: expected {expected!r}, got {actual[name]!r}"
            for name in actual
            if (expected := getattr(self, name)) is not None and actual[name] != expected
        )


@dataclass(frozen=True)
class Scenario:
    name: str
    initial: AgentContext
    observations: tuple[Observation, ...]
    expected: tuple[Expectation | None, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("scenario name must be a non-empty string")
        if not isinstance(self.initial, AgentContext):
            raise TypeError("initial must be an AgentContext")
        observations = tuple(self.observations)
        expected = tuple(self.expected)
        if any(not isinstance(item, Observation) for item in observations):
            raise TypeError("observations must contain only Observation objects")
        if expected and len(expected) != len(observations):
            raise ValueError("expected results must match observation count")
        if any(item is not None and not isinstance(item, Expectation) for item in expected):
            raise TypeError("expected results must be Expectations or None")
        object.__setattr__(self, "observations", observations)
        object.__setattr__(self, "expected", expected)


@dataclass(frozen=True)
class ScenarioResult:
    name: str
    results: tuple[StepResult, ...]
    failures: tuple[str, ...]
    steps: tuple[StepEvent, ...]
    transitions: tuple[TransitionEvent, ...]

    @property
    def passed(self) -> bool:
        return not self.failures


def run_scenario(policy: Policy, scenario: Scenario, *, agent_id: str = "agent") -> ScenarioResult:
    """Start from the same context and replay the supplied observations."""

    if not isinstance(scenario, Scenario):
        raise TypeError("scenario must be a Scenario")
    debugger = AgentDebugger(max_events=max(1, len(scenario.observations)))
    runtime = AgentRuntime(policy, scenario.initial, debugger, agent_id)
    results: list[StepResult] = []
    failures: list[str] = []
    for index, observation in enumerate(scenario.observations):
        result = runtime.step(observation)
        results.append(result)
        if scenario.expected:
            expectation = scenario.expected[index]
            if expectation is not None:
                failures.extend(f"step {index + 1}: {error}" for error in expectation.mismatches(result))
    return ScenarioResult(
        scenario.name, tuple(results), tuple(failures),
        debugger.steps(agent_id), debugger.events(agent_id),
    )


@dataclass(frozen=True)
class PolicyComparison:
    left: ScenarioResult
    right: ScenarioResult
    differing_steps: tuple[int, ...]


def compare_policies(left: Policy, right: Policy, scenario: Scenario) -> PolicyComparison:
    """Compare decisions on the exact same initial state and inputs."""

    first = run_scenario(left, scenario, agent_id="left")
    second = run_scenario(right, scenario, agent_id="right")
    differing = tuple(
        index for index, (a, b) in enumerate(zip(first.results, second.results), start=1)
        if a != b
    )
    return PolicyComparison(first, second, differing)
