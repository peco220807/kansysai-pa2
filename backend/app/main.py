from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from . import models  # noqa: F401  (registers the tables)
from .api.routes import router
from .db import Base, engine
from .errors import AppError


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)  # Alembic migrations replace this (backlog item B-02)
    yield


app = FastAPI(title="Intelligent Kanban API", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(AppError)
def app_error(_: Request, exc: AppError):
    return JSONResponse({"error": {"code": exc.code, "message": exc.message, "details": exc.details}}, exc.status)


@app.exception_handler(RequestValidationError)
def validation_error(_: Request, exc: RequestValidationError):
    fields = [".".join(str(p) for p in e["loc"][1:]) for e in exc.errors()]
    return JSONResponse({"error": {"code": "validation_error", "message": "Invalid request.",
                                   "details": {"fields": fields}}}, 400)


@app.get("/health")
def health():
    return {"status": "ok"}
