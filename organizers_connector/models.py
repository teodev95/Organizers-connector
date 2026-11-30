from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Task:
    """A task in a common format, whatever app it comes from."""

    source: str           # adapter name, e.g. "todoist"
    id: str               # the task's ID inside its own app
    title: str
    due: Optional[str] = None   # ISO date (YYYY-MM-DD) or None
    completed: bool = False

    @property
    def ref(self) -> str:
        """Global reference in the form 'adapter:id'."""
        return f"{self.source}:{self.id}"
