"""HTTP endpoints for creating and listing tasks."""

from __future__ import annotations

import structlog
from fastapi import APIRouter, Depends, Request

from .models import Task, TaskCreate
from .store import TaskStore

router = APIRouter()
logger = structlog.get_logger(__name__)


def get_task_store(request: Request) -> TaskStore:
    store: TaskStore = request.app.state.task_store
    return store


@router.post("/tasks", status_code=201, response_model=Task)
def create_task(body: TaskCreate, store: TaskStore = Depends(get_task_store)) -> Task:  # noqa: B008
    task = store.add(body)
    logger.info("task_created", task_id=task.id)
    return task


@router.get("/tasks", response_model=list[Task])
def list_tasks(store: TaskStore = Depends(get_task_store)) -> list[Task]:  # noqa: B008
    return store.list()
