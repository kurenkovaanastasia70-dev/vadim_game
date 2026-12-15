# Autonomous Agents: объяснимые решения и воспроизводимые эксперименты

`autonomous_agents` — независимый от Pygame Python-пакет для агентов с дискретными шагами. Приложение передаёт наблюдения; библиотека выбирает намерение и следующее состояние, записывает **почему** это произошло, прогоняет сценарии и помогает сравнить стратегии на одинаковых входных данных. Приложение само выполняет намерение и отвечает за внешние эффекты.

Пакет вырос из `Ghost.update_state()` нашей игры: порядок проверок, таймер состояния, переходы между режимами, причины решений, подготовка к сохранению/загрузке. В `examples/ghost_decisions.py` есть более полная политика призрака, в том числе патруль, блуждание, погоня, поиск, возврат, исчезновение и появление. Её переходы сопоставляются с действующим `Ghost` в `tests/test_ghost_library_parity.py`. **Сама игра пока не подключена к пакету**: это отдельный этап интеграции.

## Установка и запуск

Из корня репозитория игры:

```powershell
python -m pip install -e .\agent_library
python -m unittest discover -s .\agent_library\tests -v
python -m unittest tests.test_ghost_transition_contract tests.test_ghost_library_parity -v
python .\agent_library\examples\experiment_report.py
```

Пакет рассчитан на Python 3.11+ и использует только стандартную библиотеку. Примеры призрака, заявок и складского робота работают без запуска игры. Внешний импорт: `from autonomous_agents import ...`. Имя дистрибутива для `pip` сейчас `vadim-autonomous-agents`.

## Как использовать ядро

```python
from autonomous_agents import AgentContext, AgentDebugger, AgentRuntime, Observation, Rule, RulePolicy

policy = RulePolicy([
    Rule("idle", "working", "start_job", "task_available", "task_available"),
    Rule("working", "idle", "finish_job", "task_done", "task_done"),
], initial_state="idle")
debugger = AgentDebugger(max_events=100)
agent = AgentRuntime(policy, AgentContext("idle"), debugger, agent_id="worker-1")
result = agent.step(Observation({"task_available": True}))
print(result.decision)           # Decision(state='working', intent='start_job', reason='task_available')
print(debugger.steps("worker-1"))  # каждый шаг: прежний контекст, факты, решение, новый контекст
print(debugger.events("worker-1")) # только фактические смены состояний
```

`RulePolicy` перебирает правила по порядку: первое подходящее выигрывает. `Rule` умеет проверить один факт (`fact`/`expected`), дополнительные совместные условия (`all_facts`) и минимальное число шагов в состоянии (`after_steps`). Отсутствующий факт не считается `False`. Счётчик увеличивается **до** выбора правила и обнуляется при переходе. Когда правило не подошло, возвращается `Decision` с прежним состоянием, `intent="wait"`, `reason="no_rule"`.

`Policy` — договор о методе `decide(context, observation) -> Decision`. Вместо `RulePolicy` можно передать свою стратегию. Данные наблюдения и условия правила копируются, поэтому изменение исходного словаря не перепишет уже сделанное наблюдение или правило.

## Числовые наблюдения и результат действия

`Observation(facts=..., values=...)` принимает булевы факты и конечные числа (например, расстояние или процент заряда). `NumberCondition("lte", 20)` проверяет порог; доступны `lt`, `lte`, `gt`, `gte` и `eq`. Если числа в наблюдении нет, правило не срабатывает. Приложение само выбирает единицы измерения и передаёт одинаковые единицы в правила и наблюдения.

После исполнения намерения приложение может передать результат **на следующем шаге** через `ActionOutcome`. Он содержит прежнее намерение, успешность и причину. Правило может проверить `outcome_succeeded` и `outcome_intent`. Результат записывается вместе с решением в историю и экспортируется в JSON/CSV. Если результат не передан, правило с условием результата не срабатывает; библиотека не предполагает, что действие автоматически удалось.

```python
from autonomous_agents import (
    ActionOutcome, AgentContext, AgentRuntime, NumberCondition, Observation, Rule, RulePolicy,
)

policy = RulePolicy([
    Rule("idle", "dock", "request_docking", "low_battery",
         number_conditions={"battery_percent": NumberCondition("lte", 20)}),
    Rule("idle", "delivering", "request_delivery", "task_available", "task_available"),
    Rule("delivering", "blocked", "pause_navigation", "request_failed",
         outcome_succeeded=False, outcome_intent="request_delivery"),
], initial_state="idle")
agent = AgentRuntime(policy, AgentContext("idle"))
first = agent.step(Observation({"task_available": True}, values={"battery_percent": 80}))
# Приложение пытается выполнить first.decision.intent и получает отказ.
second = agent.step(Observation(
    outcome=ActionOutcome(first.decision.intent, False, "route_blocked")
))
assert second.decision.state == "blocked"
```

`ActionOutcome` относится к предыдущему намерению только по договорённости с вызывающим кодом: библиотека не исполняет действие и не проверяет достоверность сообщения о результате. При воспроизведении сценария передайте те же числовые значения и результаты в `Observation`, чтобы получить тот же журнал.

## Воспроизведение и сравнение

```python
from autonomous_agents import AgentContext, Expectation, Observation, Scenario, run_scenario

scenario = Scenario(
    "назначение заявки",
    AgentContext("new"),
    (Observation({"assignee_available": False}),
     Observation({"assignee_available": True})),
    (Expectation(state="new", intent="wait"),
     Expectation(state="assigned", reason="assignee_available")),
)
result = run_scenario(ticket_policy(), scenario)
assert result.passed, result.failures
```

В примере `ticket_policy()` определена в `examples/ticket_router.py`; при использовании кода выше её нужно импортировать оттуда или определить собственную. `Scenario` содержит начальный контекст, фиксированную последовательность наблюдений и необязательные ожидаемые результаты. `run_scenario` возвращает все решения, журнал шагов, переходы и сообщения о несовпадениях. `compare_policies(left, right, scenario)` запускает две стратегии от одного и того же старта и возвращает номера шагов, на которых их результаты расходятся.

`AgentRuntime.snapshot()` даёт версионированный `AgentSnapshot`. Его `to_dict()` можно сохранить как JSON; `AgentSnapshot.from_dict(...)` и `runtime.restore(...)` восстанавливают состояние и счётчик. Это позволяет продолжить поиск с 179-го шага, а не начать его заново. Снимок хранит состояние агента, **не** произвольные объекты игры и не состояние внешней стратегии.

## Диагностика, метрики, экспорт

`AgentDebugger.steps(agent)` хранит **каждое решение**, включая ожидание; `events(agent)` хранит только переходы. `log_event(agent=..., name=..., context=...)` и `logs(agent)` позволяют записывать события приложения, например `action_failed` или `sensor_disconnected`. Все три истории ограничены `max_events`, чтобы не накапливать память бесконечно. `summarize_trace(steps)` считает шаги, переходы, время в состояниях в единицах шагов, причины, намерения и возвраты вида A→B→A. `summarize_by_agent(steps)` разделяет метрики нескольких агентов.

`trace_to_json(steps)` и `trace_to_csv(steps)` возвращают текст для файла или отчёта; `events_to_json(logs)` и `events_to_csv(logs)` делают то же для событий приложения. `result_to_json(scenario_result)` включает в JSON результат проверок, ошибки, метрики и все записанные решения. Библиотека сама не выбирает место записи; например, приложение может сделать `Path("report.json").write_text(result_to_json(result), encoding="utf-8")`.

## Что остаётся приложению

| Библиотека | Игра, сервис или симуляция |
| --- | --- |
| Состояние, счётчик шагов, упорядоченные условия, намерение, причина | Преобразование комнат, датчиков, заявок в булевы факты |
| История решений и переходов, снимок, сценарный прогон, сравнение, метрики, отчёты | Движение, анимация, отправка сообщений, управление устройством |
| Универсальный формат результата | Обработка ошибки выполнения намерения и передача её как нового факта |

Случайный выбор приложение вычисляет **до** вызова `step()` и передаёт как факт: так зафиксированный сценарий можно повторить. Для физического робота пакет годится только для верхнеуровневых решений в симуляции; он не строит маршрут, не управляет моторами и не гарантирует безопасность. Игра и Developer Mode получат данные пакета после отдельной интеграции. Режим разработчика остаётся интерфейсом, который показывает решения и причины, а не частью переносимого ядра.

## Проверка выпуска

Собрать wheel и исходный архив можно командой `python -m build .\agent_library` при установленном `build`. Проверять нужно **установленный wheel в чистом окружении из папки вне исходников**: это обнаруживает пропущенные модули в сборке. Название и версия дистрибутива пока учебные; перед публикацией на PyPI нужно согласовать права, лицензию и имя пакета. Публикация в PyPI этим MR не выполняется.
