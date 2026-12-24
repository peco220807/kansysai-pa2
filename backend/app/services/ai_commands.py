"""AI command life cycle: proposed / needs_clarification -> executed or rejected."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.parser import CommandParser, RuleParser
from ..ai.resolvers import resolve_deadline, resolve_member
from ..config import COMMAND_TTL_HOURS
from ..errors import AppError, not_found
from ..models import AICommand, AICommandAction, ProjectMember, User, utcnow
from . import access, tasks

parser: CommandParser = RuleParser()
OPEN = ("proposed", "needs_clarification")


def create_from_text(db: Session, project_id: str, user: User, text: str) -> AICommand:
    access.require(db, project_id, user.id, "member")
    members = _members(db, project_id)
    try:
        plan = parser.parse(text, list(members.values()))
    except Exception as exc:  # the parser is an external dependency
        raise AppError(503, "ai_unavailable", "The assistant is unavailable. You can still create tasks manually.") from exc
    command = AICommand(project_id=project_id, user_id=user.id, input_type="text", transcript=text, status="proposed",
                        expires_at=utcnow() + timedelta(hours=COMMAND_TTL_HOURS))
    now = datetime.now(ZoneInfo(user.timezone))
    for i, action in enumerate(plan.actions):
        p = action.params
        matches = resolve_member(p.assignee_mention, members) if p.assignee_mention else []
        deadline = resolve_deadline(p.deadline_phrase, text, now) if p.deadline_phrase else None
        missing = [name for name, value in (("assignee", len(matches) == 1), ("deadline", deadline)) if not value]
        command.actions.append(AICommandAction(
            position=i, action_type=action.type, params=p.model_dump(),
            resolved={"title": p.title, "priority": p.priority,
                      "assignee_id": matches[0] if len(matches) == 1 else None,
                      "deadline": deadline.isoformat() if deadline else None},
            missing_fields=missing, candidates=matches if len(matches) > 1 else []))
    if plan.not_a_command:
        command.status = "rejected"
        command.clarification_question = "I can only create tasks. Nothing was changed."
    db.add(command)
    _refresh(command)
    db.commit()
    return command


def get(db: Session, command_id: str, user: User, lock: bool = False) -> AICommand:
    query = select(AICommand).where(AICommand.id == command_id, AICommand.user_id == user.id)
    command = db.scalars(query.with_for_update() if lock else query).first()
    if command is None:
        raise not_found()
    access.require(db, command.project_id, user.id)
    return command


def edit_action(db: Session, command_id: str, action_id: str, user: User, changes: dict) -> AICommand:
    """Fill or correct fields. An explicit null means the user leaves the field empty on purpose."""
    command = get(db, command_id, user, lock=True)
    _require_open(command)
    action = next((a for a in command.actions if a.id == action_id), None)
    if action is None:
        raise not_found()
    if changes.get("assignee_id") and changes["assignee_id"] not in _members(db, command.project_id):
        raise AppError(400, "assignee_not_found", "The assignee is not a member of this project.")
    resolved = dict(action.resolved)
    for key, value in changes.items():
        resolved[key] = value.isoformat() if isinstance(value, datetime) else value
    action.resolved = resolved
    done = {"assignee" if k == "assignee_id" else k for k in changes}
    action.missing_fields = [f for f in action.missing_fields if f not in done]
    _refresh(command)
    db.commit()
    return command


def confirm(db: Session, command_id: str, user: User, accept: list[str], reject: list[str]) -> AICommand:
    """Execute accepted actions in one transaction. A repeated request returns the first result."""
    command = get(db, command_id, user, lock=True)
    if command.status == "executed":
        return command
    _require_open(command)
    ids = {a.id for a in command.actions}
    if set(accept) & set(reject) or set(accept) | set(reject) != ids:
        raise AppError(400, "validation_error", "Accept or reject every proposed action exactly once.")
    accepted = [a for a in command.actions if a.id in accept]
    if any(a.missing_fields for a in accepted):
        raise AppError(422, "needs_clarification", "Fill or clear the missing fields first.")
    for action in command.actions:
        action.decision = "accepted" if action.id in accept else "rejected"
    for action in accepted:
        r = action.resolved
        task = tasks.create_task(
            db, project_id=command.project_id, user_id=user.id, title=r["title"], assignee_id=r["assignee_id"],
            deadline=datetime.fromisoformat(r["deadline"]) if r["deadline"] else None, priority=r["priority"],
            source="ai", ai_command_id=command.id)
        action.target_task_id = task.id
    command.status = "executed" if accepted else "rejected"
    db.commit()
    return command


def reject(db: Session, command_id: str, user: User) -> AICommand:
    command = get(db, command_id, user, lock=True)
    _require_open(command)
    command.status = "rejected"
    for action in command.actions:
        action.decision = "rejected"
    db.commit()
    return command


def _members(db: Session, project_id: str) -> dict[str, str]:
    rows = db.execute(select(User.id, User.full_name).join(ProjectMember, ProjectMember.user_id == User.id)
                      .where(ProjectMember.project_id == project_id))
    return {user_id: name for user_id, name in rows}


def _require_open(command: AICommand) -> None:
    expires = command.expires_at if command.expires_at.tzinfo else command.expires_at.replace(tzinfo=timezone.utc)
    if expires < utcnow():
        raise AppError(409, "command_expired", "This proposal has expired. Please send the command again.")
    if command.status not in OPEN:
        raise AppError(409, "command_not_confirmable", f"The command is already {command.status}.")


def _refresh(command: AICommand) -> None:
    if command.status not in OPEN:
        return
    unclear = [a for a in command.actions if a.missing_fields]
    command.status = "needs_clarification" if unclear else "proposed"
    command.clarification_question = "; ".join(
        f"{a.resolved['title']}: please choose {' and '.join(a.missing_fields)}" for a in unclear) or None
