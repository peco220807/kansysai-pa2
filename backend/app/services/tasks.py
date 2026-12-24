"""The only module that writes tasks. Manual and confirmed AI actions both use it."""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..errors import AppError, not_found
from ..models import Board, BoardColumn, ProjectMember, Task, TaskHistory
from . import access


def create_task(db: Session, *, project_id: str, user_id: str, title: str, assignee_id: str | None = None,
                deadline: datetime | None = None, priority: str = "medium", source: str = "ui",
                ai_command_id: str | None = None) -> Task:
    access.require(db, project_id, user_id, "member")
    if assignee_id and db.get(ProjectMember, (project_id, assignee_id)) is None:
        raise AppError(400, "assignee_not_found", "The assignee is not a member of this project.")
    column = db.scalars(select(BoardColumn).join(Board).where(
        Board.project_id == project_id, BoardColumn.category == "todo").order_by(BoardColumn.position)).first()
    task = Task(project_id=project_id, column_id=column.id, title=title, assignee_id=assignee_id, reporter_id=user_id,
                deadline=deadline, priority=priority, created_via=source, position=_next_position(db, column.id))
    db.add(task)
    db.flush()
    db.add(TaskHistory(task_id=task.id, changed_by=user_id, source=source, ai_command_id=ai_command_id,
                       field="created", old_value=None, new_value=title))
    return task


def move_task(db: Session, *, task_id: str, user_id: str, column_id: str) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise not_found()
    access.require(db, task.project_id, user_id, "member")
    column = db.get(BoardColumn, column_id)
    if column is None or db.get(Board, column.board_id).project_id != task.project_id:
        raise AppError(400, "validation_error", "The column does not belong to this board.")
    db.add(TaskHistory(task_id=task.id, changed_by=user_id, source="ui", field="column",
                       old_value=task.column_id, new_value=column_id))
    task.position = _next_position(db, column_id)
    task.column_id = column_id
    return task


def _next_position(db: Session, column_id: str) -> float:
    return (db.scalar(select(func.max(Task.position)).where(Task.column_id == column_id)) or 0) + 1
