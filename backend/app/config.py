import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./kanban.db")
JWT_SECRET = os.getenv("JWT_SECRET", "development-only-secret-change-me-32b")
ACCESS_TOKEN_MINUTES = 15
COMMAND_TTL_HOURS = 24
