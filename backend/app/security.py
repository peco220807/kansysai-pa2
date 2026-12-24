from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from .config import ACCESS_TOKEN_MINUTES, JWT_SECRET
from .db import get_db
from .errors import AppError
from .models import User

hasher = PasswordHasher()


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except Argon2Error:
        return False


def create_access_token(user_id: str) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_MINUTES)
    return jwt.encode({"sub": user_id, "exp": exp}, JWT_SECRET, algorithm="HS256")


def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    try:
        claims = jwt.decode(authorization.removeprefix("Bearer "), JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise AppError(401, "unauthorized", "Please log in.") from None
    user = db.get(User, claims["sub"])
    if user is None:
        raise AppError(401, "unauthorized", "Please log in.")
    return user
