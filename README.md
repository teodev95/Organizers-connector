# organizers-connector

One inbox for all your task apps.

organizers-connector is an open-source personal organizer that sits on top of the task apps you already use (Todoist, TickTick, Any.do, Things and others) instead of replacing them. Each app is connected through a small, pluggable **adapter**, so you can see all your tasks in one place, capture once, and decide where each item should live.

Your data stays local, open and portable. No paid automation service in the middle.

## Why

Many people end up spread across several task apps: one for work, one for personal life, one they switched to and never fully left. Today the options are copying tasks by hand or paying for closed automation services. organizers-connector is a free, transparent alternative that anyone can extend.

## Status

Early stage. Built first for my own daily use.

| Adapter  | Read tasks | Add task | Complete task | Notes |
|----------|:----------:|:--------:|:-------------:|-------|
| Todoist  | ✅ | ✅ | ✅ | Uses the official Todoist API v1 |
| TickTick | planned | planned | planned | |
| Any.do   | planned | planned | planned | |
| Things   | planned | planned | planned | macOS only (no official web API) |

## Quick start

Requires Python 3.9 or newer. No external dependencies.

```bash
git clone https://github.com/teodev95/organizers-connector.git
cd organizers-connector

# Your personal token: Todoist → Settings → Integrations → Developer
export TODOIST_TOKEN="your-token-here"

python -m organizers_connector list
python -m organizers_connector add "Buy milk" --due "tomorrow"
python -m organizers_connector done todoist:1234567890
```

Every task is shown with an ID in the form `adapter:id`, so you always know where it lives.

## Writing a new adapter

An adapter is a Python class that implements three methods. See `organizers_connector/adapters/base.py`:

```python
class MyAppAdapter(Adapter):
    name = "myapp"

    def list_tasks(self) -> list[Task]: ...
    def add_task(self, title: str, due: str | None = None) -> Task: ...
    def complete_task(self, task_id: str) -> None: ...
```

Then register it in `organizers_connector/adapters/__init__.py`. Contributions are welcome.

## Running the tests

```bash
python -m unittest discover tests
```

## License

MIT. See [LICENSE](LICENSE).
