"""Part of the BE-06 schema that the core scenario needs."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Float, ForeignKey, ForeignKeyConstraint, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def pk():
    return mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))


def created():
    return mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = pk()
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    preferred_language: Mapped[str] = mapped_column(String(2), default="ru")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Almaty")


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[str] = pk()
    name: Mapped[str] = mapped_column(String(120))
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"))


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = pk()
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)


class ProjectMember(Base):
    __tablename__ = "project_members"
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(10), default="member")  # manager, member, viewer


class Board(Base):
    __tablename__ = "boards"
    id: Mapped[str] = pk()
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(String(120))


class BoardColumn(Base):
    __tablename__ = "board_columns"
    __table_args__ = (UniqueConstraint("board_id", "position"),)
    id: Mapped[str] = pk()
    board_id: Mapped[str] = mapped_column(ForeignKey("boards.id"))
    name: Mapped[str] = mapped_column(String(60))
    position: Mapped[int] = mapped_column(Integer)
    category: Mapped[str] = mapped_column(String(12))  # todo, in_progress, done


class Task(Base):
    __tablename__ = "tasks"
    # The assignee must be a member of the same project (BE-06, section 2.3).
    __table_args__ = (ForeignKeyConstraint(
        ["project_id", "assignee_id"], ["project_members.project_id", "project_members.user_id"]),)
    id: Mapped[str] = pk()
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    column_id: Mapped[str] = mapped_column(ForeignKey("board_columns.id"))
    title: Mapped[str] = mapped_column(String(255))
    assignee_id: Mapped[str | None] = mapped_column(String(36))
    reporter_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    priority: Mapped[str] = mapped_column(String(8), default="medium")
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    position: Mapped[float] = mapped_column(Float)
    created_via: Mapped[str] = mapped_column(String(2), default="ui")  # ui, ai
    created_at: Mapped[datetime] = created()


class TaskHistory(Base):
    __tablename__ = "task_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(ForeignKey("tasks.id"))
    changed_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str] = mapped_column(String(2))
    ai_command_id: Mapped[str | None] = mapped_column(ForeignKey("ai_commands.id"))
    field: Mapped[str] = mapped_column(String(40))
    old_value: Mapped[str | None] = mapped_column(JSON)
    new_value: Mapped[str | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()


class AICommand(Base):
    __tablename__ = "ai_commands"
    id: Mapped[str] = pk()
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    input_type: Mapped[str] = mapped_column(String(5))
    transcript: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    clarification_question: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actions: Mapped[list[AICommandAction]] = relationship(order_by="AICommandAction.position")


class AICommandAction(Base):
    __tablename__ = "ai_command_actions"
    __table_args__ = (UniqueConstraint("ai_command_id", "position"),)
    id: Mapped[str] = pk()
    ai_command_id: Mapped[str] = mapped_column(ForeignKey("ai_commands.id"))
    position: Mapped[int] = mapped_column(Integer)
    action_type: Mapped[str] = mapped_column(String(20))
    params: Mapped[dict] = mapped_column(JSON)
    resolved: Mapped[dict] = mapped_column(JSON)
    missing_fields: Mapped[list] = mapped_column(JSON)
    candidates: Mapped[list] = mapped_column(JSON, default=list)
    decision: Mapped[str] = mapped_column(String(8), default="pending")
    target_task_id: Mapped[str | None] = mapped_column(ForeignKey("tasks.id"))
