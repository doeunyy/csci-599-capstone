"""Web interface. Start with: uv run uvicorn app.main:app"""
import hashlib
import os
import secrets
import time
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app import views
from app.importer import ImportRefused, import_repository
from app.security.approval_gate import ApprovalError
from app.security.rate_limit import RateLimit
from app.service import REVIEWABLE, RequestError, Service

load_dotenv()
PASSWORD = os.environ.get("TRACELOCK_REVIEWER_PASSWORD", "")
if len(PASSWORD) < 12:
    raise RuntimeError("set TRACELOCK_REVIEWER_PASSWORD (12+ characters) in .env")

SESSION_S = 8 * 3600
service = Service(Path(os.environ.get("TRACELOCK_DATA", "data")))
templates = Jinja2Templates(Path(__file__).parent / "templates")
templates.env.filters |= {"brief": views.brief, "started": views.started}
sessions: dict[str, float] = {}
logins, starts = RateLimit(10, 60), RateLimit(20, 3600)
app = FastAPI(title="TraceLock", docs_url=None, redoc_url=None, openapi_url=None)


class LoginRequired(Exception):
    pass


def reviewer(request: Request) -> None:
    key = hashlib.sha256(request.cookies.get("session", "").encode()).hexdigest()
    if sessions.get(key, 0) < time.time():
        raise LoginRequired


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    # Pages show untrusted repository text, so scripts are disabled entirely.
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(LoginRequired)
async def to_login(request: Request, exc: LoginRequired):
    return RedirectResponse("/login", 303)


@app.exception_handler(RequestError)
@app.exception_handler(ImportRefused)
@app.exception_handler(ApprovalError)
async def refused(request: Request, exc: Exception):
    return templates.TemplateResponse(request, "message.html", {"message": str(exc)}, status_code=409)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"failed": False})


@app.post("/login")
def login(request: Request, password: str = Form()):
    if not logins.allow():
        raise RequestError("too many sign-in attempts, wait a minute")
    if not secrets.compare_digest(password.encode(), PASSWORD.encode()):
        return templates.TemplateResponse(request, "login.html", {"failed": True}, status_code=401)
    token = secrets.token_urlsafe(32)
    sessions[hashlib.sha256(token.encode()).hexdigest()] = time.time() + SESSION_S
    response = RedirectResponse("/", 303)
    response.set_cookie("session", token, max_age=SESSION_S, httponly=True, samesite="strict")
    return response


@app.get("/", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def home(request: Request):
    return templates.TemplateResponse(request, "home.html", {
        "projects": [p for p in service.list_projects() if p["migratable"]], "runs": service.list_runs()})


@app.post("/projects", dependencies=[Depends(reviewer)])
def add_project(url: str = Form(), ref: str = Form("")):
    if not starts.allow():
        raise RequestError("hourly limit reached")
    import_repository(url, ref, service.projects)
    return RedirectResponse("/", 303)


@app.post("/runs", dependencies=[Depends(reviewer)])
def start(project: str = Form(), notes: str = Form("")):
    if not starts.allow():
        raise RequestError("hourly migration limit reached")
    return RedirectResponse(f"/runs/{service.start(project, notes)}", 303)


@app.get("/runs/{run_id}", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def run_page(request: Request, run_id: str):
    run = service.get_run(run_id)
    review = service.review(run_id) if run["status"] in (*REVIEWABLE, "applied", "rejected") else None
    events = service.trace(run_id)
    checks = [e for e in events if e["event"] == "verify"]
    return templates.TemplateResponse(request, "run.html", {
        "run": run, "project": service.project(run["project"]), "events": views.prepare(events), "progress": views.progress(events),
        "files": views.patch_files(review["diff"]) if review else [], "review": review, "warnings": checks[-1].get("warnings", []) if checks else [],
        "not_observed": next((e.get("not_observed", []) for e in events if e["event"] == "baseline"), [])})


@app.get("/runs/{run_id}/patch", dependencies=[Depends(reviewer)])
def download_patch(run_id: str):
    return PlainTextResponse(service.review(run_id, token=False)["diff"], headers={
        "Content-Disposition": f'attachment; filename="{service.get_run(run_id)["project"]}.patch"'})


@app.get("/runs/{run_id}/trace", dependencies=[Depends(reviewer)])
def trace(run_id: str):
    return {"run": service.get_run(run_id), "events": service.trace(run_id)}


@app.post("/runs/{run_id}/decision", dependencies=[Depends(reviewer)])
def decide(run_id: str, token: str = Form(), decision: str = Form(), tests_confirmed: bool = Form(False)):
    service.decide(run_id, token, decision == "approve", tests_confirmed)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.post("/runs/{run_id}/revision", dependencies=[Depends(reviewer)])
async def send_back(request: Request, run_id: str):
    if not starts.allow():
        raise RequestError("hourly migration limit reached")
    form = await request.form()
    choices = {k.removeprefix("change_"): str(v) for k, v in form.items() if k.startswith("change_")}
    service.send_back(run_id, str(form.get("token", "")), choices, str(form.get("instruction", "")))
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.get("/memory", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def memory_page(request: Request):
    return templates.TemplateResponse(request, "memory.html", {"lessons": service.memory.all(), "decisions": service.memory.decisions()})
