"""One place for permission rules, used by manual and AI actions."""
from sqlalchemy.orm import Session

from ..errors import AppError, not_found
from ..models import ProjectMember

RANK = {"viewer": 0, "member": 1, "manager": 2}


def require(db: Session, project_id: str, user_id: str, role: str = "viewer") -> ProjectMember:
    membership = db.get(ProjectMember, (project_id, user_id))
    if membership is None:
        raise not_found()  # do not reveal that the project exists
    if RANK[membership.role] < RANK[role]:
        raise AppError(403, "forbidden", "Your role does not allow this action.")
    return membership
