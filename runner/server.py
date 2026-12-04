"""Typed HTTP interface to the sandbox. This service holds the Docker socket; the app never does."""
import os
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from runner import sandbox_runner

TOKEN = os.environ["RUNNER_TOKEN"]


def authorized(authorization: str = Header("")) -> None:
    if not secrets.compare_digest(authorization.encode(), f"Bearer {TOKEN}".encode()):
        raise HTTPException(401)


class Task(BaseModel):
    env: dict
    files: dict[str, str] = {}
    calls: list[dict] = []


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(authorized)])


@app.exception_handler(ValueError)
@app.exception_handler(RuntimeError)
async def refused(request, exc):
    from fastapi.responses import JSONResponse
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.post("/installed")
def installed(task: Task) -> dict:
    return sandbox_runner.installed(task.env)


@app.post("/record")
def record(task: Task) -> list[dict]:
    return sandbox_runner.record(task.env, task.files)


@app.post("/reach")
def reach(task: Task) -> dict:
    return sandbox_runner.reach(task.env, task.files, task.calls)


@app.post("/profile")
def profile(task: Task) -> dict:
    return sandbox_runner.profile(task.env, task.files, task.calls)


@app.post("/tests")
def tests(task: Task) -> dict:
    return sandbox_runner.run_tests(task.env, task.files)
