# organizers-connector

One inbox for all your task apps.

organizers-connector is an open-source personal organizer that sits on top of the task apps you already use (Todoist, TickTick, Any.do, Notion, Apple Reminders, Microsoft To Do, Google Tasks and others) instead of replacing them. Each app is connected through a small, pluggable **adapter**, so you can see all your tasks in one place, capture once, and decide where each item should live.

Your data stays local, open and portable. No paid automation service in the middle.

## Why

Many people end up spread across several task apps: one for work, one for personal life, one they switched to and never fully left. Today the options are copying tasks by hand or paying for closed automation services. organizers-connector is a free, transparent alternative that anyone can extend.

## Status

Early stage. Built first for my own daily use.

| Adapter  | Read tasks | Add task | Complete task | Notes |
|----------|:----------:|:--------:|:-------------:|-------|
| Todoist  | ✅ | ✅ | ✅ | Uses the official Todoist API v1 |
| TickTick | ✅ | ✅ | ✅ | Official Open API; one-time OAuth setup, see below |
| Any.do   | ✅ | ✅ | ❌ | Through Any.do's official MCP server; completing tasks from code is not allowed by Any.do |
| Notion   | ✅ | ✅ | ✅ | Any database with a title, a checkbox and a date property |
| Apple Reminders | ✅ | ✅ | ✅ | macOS only; syncs to iPhone through iCloud |
| Microsoft To Do | ✅ | ✅ | ✅ | Official Microsoft Graph API |
| Google Tasks | ✅ | ✅ | ✅ | Official Google Tasks API |
| Things   | planned | planned | planned | macOS only (no official web API) |

## Quick start

Requires Python 3.9 or newer. No external dependencies.

```bash
git clone https://github.com/teodev95/organizers-connector.git
cd organizers-connector

# Put your personal token in a local .env file (never committed)
cp .env.example .env
# then open .env and paste your Todoist token after TODOIST_TOKEN=

python -m organizers_connector list      # add -v to see why an app is skipped
python -m organizers_connector add "Buy milk" --due "tomorrow"
python -m organizers_connector done todoist:1234567890
```

Every task is shown with an ID in the form `adapter:id`, so you always know where it lives.

### Connecting TickTick (one time)

TickTick uses OAuth, so you register your own free app once:

1. Go to https://developer.ticktick.com, sign in and choose **Manage Apps** → **New App**.
2. Set the **OAuth redirect URL** to `http://127.0.0.1:8765/callback`.
3. Copy the app's **Client ID** and **Client Secret** into your `.env` (`TICKTICK_CLIENT_ID=` and `TICKTICK_CLIENT_SECRET=`).
4. Run `python -m organizers_connector auth ticktick`, log in in the browser and click **Allow**.

The token is saved in your local `.env`. The whole exchange happens between your computer and TickTick.

### Connecting Any.do (one time)

Any.do has no public REST API: its official MCP server is the supported way for code to reach your tasks. Just run:

```bash
python -m organizers_connector auth anydo
```

Log in in the browser and approve access. organizers-connector registers itself with Any.do automatically, and the token is saved in your local `.env` and renewed when it expires. New tasks go to your first Any.do list, or to the list named in `ANYDO_DEFAULT_LIST=` in `.env`.

### Connecting Notion

1. Go to https://www.notion.so/profile/integrations, create an **internal integration** and copy its secret into `.env` as `NOTION_TOKEN=`.
2. Open your tasks database in Notion → **⋯** → **Connections** → add your integration. The integration sees only the pages you share with it.
3. Copy the database ID (the 32-character code in its link) into `.env` as `NOTION_TASKS_DATABASE=`.

The database needs a title property, a checkbox and a date. If yours use other names than `Name`, `Done` and `Due`, set `NOTION_TITLE_PROPERTY`, `NOTION_DONE_PROPERTY` and `NOTION_DUE_PROPERTY`.

### Connecting Apple Reminders (Mac only)

Nothing to set up. The first time, macOS asks whether Terminal may control Reminders: click **OK**. New reminders go to your default list.

### Connecting Microsoft To Do

1. At https://entra.microsoft.com → **App registrations** → **New registration**: any name, supported account types *"Accounts in any organizational directory and personal Microsoft accounts"*, no redirect URI.
2. In the new app: **Authentication** → enable **Allow public client flows** → Save.
3. Copy the **Application (client) ID** into `.env` as `MSTODO_CLIENT_ID=`.
4. Run `python -m organizers_connector auth microsoft` and enter the code shown in the Terminal.

### Connecting Google Tasks

1. At https://console.cloud.google.com create a project and enable the **Google Tasks API**.
2. **OAuth consent screen**: type *External*, add yourself as a **test user**.
3. **Credentials** → **Create credentials** → **OAuth client ID** → type **Desktop app**. Copy the client ID and secret into `.env` as `GOOGLE_CLIENT_ID=` and `GOOGLE_CLIENT_SECRET=`.
4. Run `python -m organizers_connector auth google`.

Note: while the Google app is in *testing* mode, Google may ask you to sign in again about once a week.

## Use it from Claude (MCP server)

organizers-connector is also a local **MCP server**, so an AI client such as the Claude desktop app can read and manage the tasks of all your connected apps through one connector. For example: *"what do I have due this week?"* or *"add 'renew SIUMB membership' to Todoist and TickTick for Friday"*.

```bash
python -m organizers_connector install-claude
```

Then quit and reopen the Claude desktop app. The command adds one entry to Claude's configuration, keeps any other servers you have, and saves a backup (`claude_desktop_config.json.bak`).

Tools offered: `list_apps`, `list_tasks`, `add_task` (to one or more apps at once), `complete_task`.

The server runs on your computer, started by the Claude app, and opens no network port. Note that **the tasks the AI reads are sent to the AI provider** as part of the conversation, like anything else you share in a chat.

## Privacy and security

- **Your tokens stay on your computer.** They are read from a local `.env` file or from environment variables. `.env` is listed in `.gitignore`, so git never publishes it.
- **Your tasks stay on your computer.** organizers-connector talks directly to each app's official API. There is no server in the middle, no analytics, no telemetry.
- **When used through an AI client**, the tasks the AI reads become part of that conversation with the AI provider. The tokens never do.
- **Nothing is stored.** Tasks are fetched when you run a command and printed on screen; nothing is written to disk.
- If a token is ever exposed, revoke it from the app's settings and create a new one.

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
