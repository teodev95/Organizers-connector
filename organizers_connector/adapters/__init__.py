from organizers_connector.adapters.anydo import AnyDoAdapter
from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.adapters.ticktick import TickTickAdapter
from organizers_connector.adapters.todoist import TodoistAdapter

# Register new adapters here: name -> class
ADAPTERS = {
    TodoistAdapter.name: TodoistAdapter,
    TickTickAdapter.name: TickTickAdapter,
    AnyDoAdapter.name: AnyDoAdapter,
}

__all__ = ["Adapter", "AnyDoAdapter", "AdapterError", "ADAPTERS", "TickTickAdapter", "TodoistAdapter"]
