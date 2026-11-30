from organizers_connector.adapters.anydo import AnyDoAdapter
from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.adapters.google import GoogleTasksAdapter
from organizers_connector.adapters.microsoft import MicrosoftToDoAdapter
from organizers_connector.adapters.notion import NotionAdapter
from organizers_connector.adapters.reminders import RemindersAdapter
from organizers_connector.adapters.ticktick import TickTickAdapter
from organizers_connector.adapters.todoist import TodoistAdapter

# Register new adapters here: name -> class
ADAPTERS = {
    TodoistAdapter.name: TodoistAdapter,
    TickTickAdapter.name: TickTickAdapter,
    AnyDoAdapter.name: AnyDoAdapter,
    NotionAdapter.name: NotionAdapter,
    RemindersAdapter.name: RemindersAdapter,
    MicrosoftToDoAdapter.name: MicrosoftToDoAdapter,
    GoogleTasksAdapter.name: GoogleTasksAdapter,
}

__all__ = ["Adapter", "AdapterError", "ADAPTERS", "AnyDoAdapter", "GoogleTasksAdapter",
           "MicrosoftToDoAdapter", "NotionAdapter", "RemindersAdapter", "TickTickAdapter",
           "TodoistAdapter"]
