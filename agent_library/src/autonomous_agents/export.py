"""Portable JSON and CSV reports; callers choose where to save them."""

import csv
import io
import json
from typing import Iterable

from .debugger import AgentEvent, StepEvent
from .metrics import summarize_trace
from .scenarios import ScenarioResult


def _row(step: StepEvent) -> dict[str, object]:
    return {
        "sequence": step.sequence,
        "agent": step.agent,
        "before_state": step.before.state,
        "before_steps": step.before.steps_in_state,
        "observation": dict(step.observation),
        "values": dict(step.values),
        "outcome": None if step.outcome is None else {
            "intent": step.outcome.intent,
            "succeeded": step.outcome.succeeded,
            "reason": step.outcome.reason,
        },
        "after_state": step.after.state,
        "after_steps": step.after.steps_in_state,
        "intent": step.decision.intent,
        "reason": step.decision.reason,
    }


def trace_to_json(steps: Iterable[StepEvent]) -> str:
    """Export every decision, including waits, without writing a file."""

    return json.dumps([_row(step) for step in steps], ensure_ascii=False, indent=2)


def trace_to_csv(steps: Iterable[StepEvent]) -> str:
    """Export a spreadsheet-friendly table; observations occupy one JSON cell."""

    fields = (
        "sequence", "agent", "before_state", "before_steps", "observation", "values", "outcome",
        "after_state", "after_steps", "intent", "reason",
    )
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for step in steps:
        row = _row(step)
        row["observation"] = json.dumps(row["observation"], ensure_ascii=False, sort_keys=True)
        row["values"] = json.dumps(row["values"], ensure_ascii=False, sort_keys=True)
        row["outcome"] = json.dumps(row["outcome"], ensure_ascii=False, sort_keys=True)
        writer.writerow(row)
    return output.getvalue()


def events_to_json(events: Iterable[AgentEvent]) -> str:
    return json.dumps([
        {"sequence": event.sequence, "agent": event.agent, "name": event.name,
         "context": dict(event.context)}
        for event in events
    ], ensure_ascii=False, indent=2)


def events_to_csv(events: Iterable[AgentEvent]) -> str:
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=("sequence", "agent", "name", "context"))
    writer.writeheader()
    for event in events:
        writer.writerow({
            "sequence": event.sequence, "agent": event.agent, "name": event.name,
            "context": json.dumps(dict(event.context), ensure_ascii=False, sort_keys=True),
        })
    return output.getvalue()


def result_to_json(result: ScenarioResult) -> str:
    """Include assertion failures and metrics in a shareable experiment report."""

    if not isinstance(result, ScenarioResult):
        raise TypeError("result must be a ScenarioResult")
    return json.dumps({
        "scenario": result.name,
        "passed": result.passed,
        "failures": list(result.failures),
        "metrics": summarize_trace(result.steps).to_dict(),
        "steps": [_row(step) for step in result.steps],
    }, ensure_ascii=False, indent=2)
