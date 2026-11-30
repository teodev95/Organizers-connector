from organizers_connector.adapters.base import Adapter, AdapterError
from organizers_connector.adapters.todoist import TodoistAdapter

# Register new adapters here: name -> class
ADAPTERS = {
    TodoistAdapter.name: TodoistAdapter,
}

__all__ = ["Adapter", "AdapterError", "ADAPTERS", "TodoistAdapter"]
