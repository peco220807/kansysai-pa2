from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.schemas import Priority
from ..db import get_db
from ..errors import AppError, not_found
from ..models import Board, BoardColumn, Project, ProjectMember, Task, User, Workspace
from ..security import create_access_token, current_user, hasher, verify_password
from ..services import access, ai_commands, tasks

router = APIRouter(prefix="/api/v1")


class Register(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(pattern=r"\S", max_length=120)
    preferred_language: Literal["kk", "ru", "en"] = "ru"
    timezone: str = "Asia/Almaty"

    @field_validator("timezone")
    @classmethod
    def known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError, OSError):
            raise ValueError("unknown time zone") from None
        return value


class Login(BaseModel):
    email: str
    password: str


class Named(BaseModel):
    name: str = Field(pattern=r"\S", max_length=120)
    description: str | None = None


class AddMember(BaseModel):
    user_id: str
    role: Literal["manager", "member", "viewer"] = "member"


class NewTask(BaseModel):
    title: str = Field(pattern=r"\S", max_length=255)
    assignee_id: str | None = None
    deadline: datetime | None = None
    priority: Priority = "medium"


class Move(BaseModel):
    column_id: str


class TextCommand(BaseModel):
    text: str = Field(pattern=r"\S", max_length=5000)


class EditAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(default="", pattern=r"\S", max_length=255)
    assignee_id: str | None = None
    deadline: datetime | None = None
    priority: Priority = "medium"


class Confirm(BaseModel):
    accept: list[str] = []
    reject: list[str] = []


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name,
            "preferred_language": u.preferred_language, "timezone": u.timezone}


def project_out(p: Project) -> dict:
    return {"id": p.id, "workspace_id": p.workspace_id, "name": p.name, "description": p.description}


def task_out(t: Task) -> dict:
    return {"id": t.id, "title": t.title, "assignee_id": t.assignee_id, "deadline": t.deadline,
            "priority": t.priority, "column_id": t.column_id, "created_via": t.created_via}


def command_out(c) -> dict:
    return {"id": c.id, "status": c.status, "transcript": c.transcript,
            "clarification_question": c.clarification_question, "expires_at": c.expires_at,
            "actions": [{"id": a.id, "type": a.action_type, "params": a.params, "resolved": a.resolved,
                         "missing_fields": a.missing_fields, "candidates": a.candidates,
                         "decision": a.decision, "target_task_id": a.target_task_id} for a in c.actions]}


@router.post("/auth/register", status_code=201)
def register(body: Register, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise AppError(409, "conflict", "This email is already registered.")
    user = User(email=email, password_hash=hasher.hash(body.password), full_name=body.full_name.strip(),
                preferred_language=body.preferred_language, timezone=body.timezone)
    db.add(user)
    db.commit()
    return user_out(user)


@router.post("/auth/login")
def login(body: Login, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(user.password_hash, body.password):
        raise AppError(401, "unauthorized", "Wrong email or password.")
    return {"access_token": create_access_token(user.id)}


@router.get("/users/me")
def me(user: User = Depends(current_user)):
    return user_out(user)


@router.post("/workspaces", status_code=201)
def create_workspace(body: Named, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ws = Workspace(name=body.name, owner_id=user.id)
    db.add(ws)
    db.commit()
    return {"id": ws.id, "name": ws.name, "role": "owner"}


@router.post("/workspaces/{workspace_id}/projects", status_code=201)
def create_project(workspace_id: str, body: Named, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ws = db.get(Workspace, workspace_id)
    if ws is None or ws.owner_id != user.id:
        raise not_found()
    project = Project(workspace_id=ws.id, name=body.name, description=body.description)
    db.add(project)
    db.flush()
    board = Board(project_id=project.id, name="Main board")
    db.add_all([board, ProjectMember(project_id=project.id, user_id=user.id, role="manager")])
    db.flush()
    for i, (name, category) in enumerate([("To Do", "todo"), ("In Progress", "in_progress"), ("Done", "done")]):
        db.add(BoardColumn(board_id=board.id, name=name, position=i, category=category))
    db.commit()
    return project_out(project)


@router.get("/workspaces/{workspace_id}/projects")
def list_projects(workspace_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Project).join(ProjectMember).where(
        Project.workspace_id == workspace_id, ProjectMember.user_id == user.id))
    return [project_out(p) for p in rows]


@router.post("/projects/{project_id}/members", status_code=201)
def add_member(project_id: str, body: AddMember, user: User = Depends(current_user), db: Session = Depends(get_db)):
    access.require(db, project_id, user.id, "manager")
    new = db.get(User, body.user_id)
    if new is None:
        raise not_found()
    if db.get(ProjectMember, (project_id, new.id)):
        raise AppError(409, "conflict", "This user is already a member.")
    db.add(ProjectMember(project_id=project_id, user_id=new.id, role=body.role))
    db.commit()
    return {"user_id": new.id, "full_name": new.full_name, "email": new.email, "role": body.role}


@router.get("/projects/{project_id}/board")
def get_board(project_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    access.require(db, project_id, user.id)
    board = db.scalars(select(Board).where(Board.project_id == project_id)).one()
    columns = db.scalars(select(BoardColumn).where(BoardColumn.board_id == board.id).order_by(BoardColumn.position))
    return {"id": board.id, "columns": [
        {"id": c.id, "name": c.name, "category": c.category, "tasks": [
            task_out(t) for t in db.scalars(select(Task).where(Task.column_id == c.id).order_by(Task.position))]}
        for c in columns]}


@router.post("/projects/{project_id}/tasks", status_code=201)
def create_task(project_id: str, body: NewTask, user: User = Depends(current_user), db: Session = Depends(get_db)):
    task = tasks.create_task(db, project_id=project_id, user_id=user.id, **body.model_dump())
    db.commit()
    return task_out(task)


@router.post("/tasks/{task_id}/move")
def move_task(task_id: str, body: Move, user: User = Depends(current_user), db: Session = Depends(get_db)):
    task = tasks.move_task(db, task_id=task_id, user_id=user.id, column_id=body.column_id)
    db.commit()
    return task_out(task)


@router.post("/projects/{project_id}/ai-commands/text", status_code=202)
def text_command(project_id: str, body: TextCommand, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return command_out(ai_commands.create_from_text(db, project_id, user, body.text))


@router.get("/ai-commands/{command_id}")
def get_command(command_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return command_out(ai_commands.get(db, command_id, user))


@router.patch("/ai-commands/{command_id}/actions/{action_id}")
def edit_action(command_id: str, action_id: str, body: EditAction, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_unset=True)
    return command_out(ai_commands.edit_action(db, command_id, action_id, user, changes))


@router.post("/ai-commands/{command_id}/confirm")
def confirm(command_id: str, body: Confirm, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return command_out(ai_commands.confirm(db, command_id, user, body.accept, body.reject))


@router.post("/ai-commands/{command_id}/reject")
def reject(command_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return command_out(ai_commands.reject(db, command_id, user))
