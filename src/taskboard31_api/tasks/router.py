"""HTTP endpoints for creating and listing tasks."""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request

from .db import StorageUnavailable
from .models import Task, TaskCreate
from .store import TaskStore

router = APIRouter()
logger = structlog.get_logger(__name__)


def get_task_store(request: Request) -> TaskStore:
    store: TaskStore = request.app.state.task_store
    return store


def _unavailable(exc: StorageUnavailable) -> HTTPException:
    logger.error("storage_unavailable", error=type(exc).__name__)
    return HTTPException(status_code=503, detail="Database unavailable")


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(body: TaskCreate, store: TaskStore = Depends(get_task_store)) -> Task:  # noqa: B008
    try:
        task = store.add(body)
    except StorageUnavailable as exc:
        raise _unavailable(exc) from exc
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: TaskStore = Depends(get_task_store)) -> list[Task]:  # noqa: B008
    try:
        return store.list()
    except StorageUnavailable as exc:
        raise _unavailable(exc) from exc
