from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List, Optional

from organizers_connector.models import Task


class AdapterError(Exception):
    """Raised when an adapter cannot talk to its app."""


class Adapter(ABC):
    """Base class every app adapter implements."""

    name: str = ""

    @abstractmethod
    def list_tasks(self) -> List[Task]:
        """Return the active (not completed) tasks."""

    @abstractmethod
    def add_task(self, title: str, due: Optional[str] = None) -> Task:
        """Create a task and return it."""

    @abstractmethod
    def complete_task(self, task_id: str) -> None:
        """Mark a task as completed."""
