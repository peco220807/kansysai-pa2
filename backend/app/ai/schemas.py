"""Action plan returned by a CommandParser. It holds mentions as spoken, never database IDs."""
from typing import Literal

from pydantic import BaseModel, Field

Priority = Literal["low", "medium", "high", "urgent"]


class CreateTaskParams(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    assignee_mention: str | None = None
    deadline_phrase: str | None = None
    priority: Priority = "medium"


class PlannedAction(BaseModel):
    type: Literal["create_task"] = "create_task"
    params: CreateTaskParams


class ActionPlan(BaseModel):
    actions: list[PlannedAction] = []
    not_a_command: bool = False
