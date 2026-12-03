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


class ProfileRequest(BaseModel):
    dependency: str
    version: str
    files: dict[str, str]
    corpus: list[dict]


class TestRequest(BaseModel):
    dependency: str
    version: str
    files: dict[str, str]


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(authorized)])


@app.post("/profile")
def profile(req: ProfileRequest) -> dict:
    return sandbox_runner.profile(req.dependency, req.version, req.files, req.corpus)


@app.post("/tests")
def tests(req: TestRequest) -> dict:
    return sandbox_runner.run_tests(req.dependency, req.version, req.files)
