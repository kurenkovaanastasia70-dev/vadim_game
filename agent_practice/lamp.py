"""Independent lamp visualization; students implement only lamp_policy.py."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from autonomous_agents import AgentContext, AgentDebugger, AgentRuntime, Observation
if __package__:
    from .lamp_policy import make_policy
else:
    from lamp_policy import make_policy


class LampApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.dark = tk.BooleanVar(value=False)
        self.info = tk.StringVar()
        self.history = tk.StringVar()
        self.reset_model()

        root.title("Практика 2 · Автоматическая лампа")
        root.geometry("570x440")
        root.minsize(490, 400)
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Автоматическая лампа", font=("Segoe UI", 22, "bold")).pack(anchor="w")
        ttk.Label(
            frame, text="Правила ученик пишет в lamp_policy.py. Здесь уже готова визуализация.",
            wraplength=520,
        ).pack(anchor="w", pady=(2, 14))
        self.canvas = tk.Canvas(frame, height=180, highlightthickness=0)
        self.canvas.pack(fill="x")
        ttk.Checkbutton(frame, text="На улице темно", variable=self.dark, command=self.refresh).pack(
            anchor="w", pady=12
        )
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="w")
        ttk.Button(buttons, text="Шаг агента", command=self.step).pack(side="left")
        ttk.Button(buttons, text="Сброс", command=self.reset).pack(side="left", padx=8)
        ttk.Label(frame, textvariable=self.info).pack(anchor="w", pady=(14, 6))
        ttk.Label(frame, textvariable=self.history, wraplength=520, justify="left").pack(anchor="w")
        self.refresh()

    def reset_model(self) -> None:
        self.debugger = AgentDebugger(max_events=20)
        self.agent = AgentRuntime(make_policy(), AgentContext("выключена"), self.debugger, agent_id="lamp")
        self.lamp_is_lit = False

    def step(self) -> None:
        result = self.agent.step(Observation({"dark": self.dark.get()}))
        # Библиотека выбирает намерение; приложение меняет свет.
        if result.decision.intent == "включить":
            self.lamp_is_lit = True
        elif result.decision.intent == "выключить":
            self.lamp_is_lit = False
        self.refresh()

    def reset(self) -> None:
        self.reset_model()
        self.refresh()

    def refresh(self) -> None:
        dark = self.dark.get()
        self.canvas.configure(bg="#26324a" if dark else "#dfebf7")
        self.canvas.delete("all")
        center = max(self.canvas.winfo_width(), 450) // 2
        self.canvas.create_line(center, 115, center, 172, fill="#5a5a66", width=9)
        self.canvas.create_oval(
            center - 47, 28, center + 47, 122,
            fill="#ffe070" if self.lamp_is_lit else "#a4a9b5", outline="",
        )
        self.canvas.create_text(
            center, 78, text="СВЕТ" if self.lamp_is_lit else "ВЫКЛ",
            fill="#3b3b48", font=("Segoe UI", 13, "bold"),
        )
        self.info.set(
            f"Наблюдение: {'темно' if dark else 'светло'}  ·  "
            f"Состояние агента: {self.agent.context.state}  ·  "
            f"Лампа: {'горит' if self.lamp_is_lit else 'выключена'}"
        )
        steps = self.debugger.steps("lamp")[-3:]
        self.history.set("\n".join(
            f"{item.before.state} → {item.after.state}: "
            f"{item.decision.intent} ({item.decision.reason})"
            for item in steps
        ) or "Пока нет решений. Добавьте правила и сделайте шаг.")


if __name__ == "__main__":
    window = tk.Tk()
    LampApp(window)
    window.mainloop()
