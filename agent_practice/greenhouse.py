"""Guided example: a greenhouse controller using the installed agent library."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from autonomous_agents import (
    ActionOutcome,
    AgentContext,
    AgentDebugger,
    AgentRuntime,
    NumberCondition,
    Observation,
    Rule,
    RulePolicy,
)


def make_policy() -> RulePolicy:
    """Choose an intention; the greenhouse application performs the watering."""
    return RulePolicy(
        [
            Rule(
                "idle", "watering", "water", "soil_is_dry",
                fact="tank_full",
                number_conditions={"moisture": NumberCondition("lte", 30)},
            ),
            Rule(
                "idle", "blocked", "refill", "tank_is_empty",
                fact="tank_full", expected=False,
                number_conditions={"moisture": NumberCondition("lte", 30)},
            ),
            Rule(
                "watering", "idle", "wait", "watering_succeeded",
                outcome_succeeded=True, outcome_intent="water",
            ),
            Rule(
                "watering", "blocked", "refill", "watering_failed",
                outcome_succeeded=False, outcome_intent="water",
            ),
            Rule("blocked", "idle", "wait", "tank_refilled", fact="tank_full"),
        ],
        initial_state="idle",
    )


class Greenhouse:
    """The small application around the policy: sensors and real effects."""

    def __init__(self) -> None:
        self.moisture = 45
        self.tank_full = True
        self.debugger = AgentDebugger(max_events=30)
        self.agent = AgentRuntime(
            make_policy(), AgentContext("idle"), self.debugger, agent_id="plant"
        )
        self.pending_outcome: ActionOutcome | None = None

    def step(self):
        observation = Observation(
            facts={"tank_full": self.tank_full},
            values={"moisture": self.moisture},
            outcome=self.pending_outcome,
        )
        self.pending_outcome = None
        result = self.agent.step(observation)
        if result.decision.intent == "water":
            # Only the application changes the physical world and reports the result.
            if self.tank_full:
                self.moisture = min(100, self.moisture + 25)
                self.pending_outcome = ActionOutcome("water", True, "water_added")
            else:
                self.pending_outcome = ActionOutcome("water", False, "tank_empty")
        return result


class GreenhouseApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.model = Greenhouse()
        self.moisture_var = tk.IntVar(value=self.model.moisture)
        self.tank_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar()
        self.history_var = tk.StringVar()

        root.title("Практика 1 · Умная теплица")
        root.geometry("620x550")
        root.minsize(540, 500)
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Умная теплица", font=("Segoe UI", 22, "bold")).pack(anchor="w")
        ttk.Label(
            frame,
            text="Наблюдаем → выбираем правило → приложение поливает → сообщаем результат",
            wraplength=560,
        ).pack(anchor="w", pady=(2, 14))

        self.canvas = tk.Canvas(frame, height=175, bg="#eef8f1", highlightthickness=0)
        self.canvas.pack(fill="x")
        ttk.Label(frame, text="Влажность почвы, %").pack(anchor="w", pady=(15, 0))
        ttk.Scale(
            frame, from_=0, to=100, variable=self.moisture_var,
            command=lambda _value: self.refresh(),
        ).pack(fill="x")
        ttk.Checkbutton(
            frame, text="В баке есть вода", variable=self.tank_var,
            command=self.refresh,
        ).pack(anchor="w", pady=10)

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(0, 12))
        ttk.Button(buttons, text="Шаг агента", command=self.step).pack(side="left")
        ttk.Button(buttons, text="Сброс", command=self.reset).pack(side="left", padx=8)
        ttk.Label(frame, textvariable=self.status_var, wraplength=560).pack(anchor="w")
        ttk.Separator(frame).pack(fill="x", pady=13)
        ttk.Label(frame, text="История решений", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        ttk.Label(frame, textvariable=self.history_var, wraplength=560, justify="left").pack(anchor="w")
        self.refresh()

    def refresh(self) -> None:
        self.model.moisture = round(self.moisture_var.get())
        self.model.tank_full = self.tank_var.get()
        moisture = self.model.moisture
        self.canvas.delete("all")
        width = max(self.canvas.winfo_width(), 500)
        center = width // 2
        self.canvas.create_rectangle(center - 75, 120, center + 75, 165, fill="#885d40", outline="")
        self.canvas.create_line(center, 125, center, 65, fill="#397d4a", width=9)
        leaf_color = "#32985a" if moisture > 30 else "#ae9b4a"
        self.canvas.create_oval(center - 75, 45, center + 5, 95, fill=leaf_color, outline="")
        self.canvas.create_oval(center - 5, 25, center + 75, 75, fill=leaf_color, outline="")
        self.canvas.create_text(16, 16, anchor="nw", text=f"Почва: {moisture}%", fill="#243b32")
        self.canvas.create_text(
            width - 16, 16, anchor="ne",
            text="Бак: полный" if self.model.tank_full else "Бак: пустой", fill="#243b32",
        )
        self.status_var.set(
            f"Состояние: {self.model.agent.context.state}  ·  "
            f"Следующий шаг: {'получим результат полива' if self.model.pending_outcome else 'новое наблюдение'}"
        )
        steps = self.model.debugger.steps("plant")[-4:]
        self.history_var.set("\n".join(
            f"{item.before.state} → {item.after.state}: "
            f"{item.decision.intent} ({item.decision.reason})"
            for item in steps
        ) or "Пока нет решений. Уменьшите влажность и нажмите «Шаг агента».")

    def step(self) -> None:
        self.model.moisture = round(self.moisture_var.get())
        self.model.tank_full = self.tank_var.get()
        self.model.step()
        self.moisture_var.set(self.model.moisture)
        self.refresh()

    def reset(self) -> None:
        self.model = Greenhouse()
        self.moisture_var.set(self.model.moisture)
        self.tank_var.set(self.model.tank_full)
        self.refresh()


if __name__ == "__main__":
    window = tk.Tk()
    GreenhouseApp(window)
    window.mainloop()
