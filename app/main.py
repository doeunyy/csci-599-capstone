"""Web interface. Start with: uv run uvicorn app.main:app"""
import hashlib
import os
import secrets
import threading
import time
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app import views
from app.github import PullRequestRefused
from app.importer import ImportRefused, import_repository
from app.recordings import MAX_BYTES
from app.scanner import BREAKS, DAY_S, SILENT, running
from app.security.approval_gate import ApprovalError
from app.security.rate_limit import RateLimit
from app.service import REVIEWABLE, RequestError, Service
from app.upgrade_prs import HOUR_S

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
threading.Thread(target=service.scanner.keep_watching, daemon=True).start()
threading.Thread(target=service.pulls.keep_watching, daemon=True).start()


class LoginRequired(Exception):
    pass


def refuse(text: str, project: str = "") -> RequestError:
    """A guardrail refused a request. It is logged for the security page."""
    service.activity.note("Guardrail", project, text, failed=True)
    return RequestError(text)


def allow_start(project: str = "") -> None:
    if not starts.allow():
        raise refuse("hourly limit of scans and migrations reached", project)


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
@app.exception_handler(PullRequestRefused)
async def refused(request: Request, exc: Exception):
    if isinstance(exc, ApprovalError):
        service.activity.note("Guardrail", "", f"approval refused at {request.url.path}: {exc}", failed=True)
    return templates.TemplateResponse(request, "message.html", {"message": str(exc)}, status_code=409)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request, "login.html", {"failed": False})


@app.post("/login")
def login(request: Request, password: str = Form()):
    if not logins.allow():
        raise refuse("too many sign-in attempts, wait a minute")
    if not secrets.compare_digest(password.encode(), PASSWORD.encode()):
        service.activity.note("Guardrail", "", "sign-in with a wrong password", failed=True)
        return templates.TemplateResponse(request, "login.html", {"failed": True}, status_code=401)
    token = secrets.token_urlsafe(32)
    sessions[hashlib.sha256(token.encode()).hexdigest()] = time.time() + SESSION_S
    response = RedirectResponse("/", 303)
    response.set_cookie("session", token, max_age=SESSION_S, httponly=True, samesite="strict")
    return response


@app.get("/", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def home(request: Request):
    projects = service.list_projects()
    repositories = [{**p, "watch": service.scanner.watch(p["name"]), "vulnerable": list(service.scanner.vulnerable(p["name"])),
                     "risky": [u["dependency"] for u in service.scanner.results(p["name"]) if u["outcome"] in (BREAKS, SILENT)]}
                    for p in projects if p.get("source")]
    return templates.TemplateResponse(request, "home.html", {
        "projects": [p for p in projects if p["migratable"]], "repositories": repositories, "runs": service.list_runs()})


@app.post("/projects", dependencies=[Depends(reviewer)])
def add_project(url: str = Form(), ref: str = Form("")):
    allow_start()
    import_repository(url, ref, service.projects)
    return RedirectResponse("/", 303)


@app.get("/projects/{name}", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def project_page(request: Request, name: str):
    project = next((p for p in service.list_projects() if p["name"] == name), None)
    if project is None:
        raise RequestError("no such project")
    repository = service.repository(name) if project.get("source") else ""
    return templates.TemplateResponse(request, "project.html", {
        "project": project, "upgrades": service.scanner.results(name), "watch": service.scanner.watch(name), "calls": service.call_count(name),
        "pulls": service.pulls.results(repository) if repository else [], "pull_watch": service.pulls.watch(repository) if repository else None,
        "repository": repository, "runs": [r for r in service.list_runs() if r["project"] == name],
        "plan": service.plans.get(name), "states": {r["id"]: r for r in service.list_runs()}})


@app.get("/recorder.py", dependencies=[Depends(reviewer)])
def recorder_file():
    return FileResponse(Path(__file__).parent / "recorder.py", filename="tracelock_recorder.py", media_type="text/x-python")


@app.post("/projects/{name}/calls", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def upload_calls(request: Request, name: str, recording: UploadFile = File()):
    try:
        report = service.add_calls(name, recording.file.read(MAX_BYTES + 1))
    except RequestError as exc:
        raise refuse(f"recording refused: {exc}", name) from exc
    if report["malformed"] or report["unknown_function"]:
        service.activity.note("Guardrail", name, f"recording: {report['malformed']} malformed calls and {report['unknown_function']} calls of unknown functions left out", failed=True)
    return templates.TemplateResponse(request, "recorded.html", {"name": name, "report": report})


@app.post("/projects/{name}/scan", dependencies=[Depends(reviewer)])
def scan(name: str):
    if name not in {p["name"] for p in service.list_projects()}:
        raise RequestError("no such project")
    if running(service.scanner.watch(name)["status"]):
        raise RequestError("a scan is running")
    allow_start(name)
    threading.Thread(target=service.scanner.scan, args=(name, True), daemon=True).start()
    time.sleep(0.5)  # so that the page already shows the scan
    return RedirectResponse(f"/projects/{name}", 303)


@app.post("/projects/{name}/written-calls", dependencies=[Depends(reviewer)])
def write_calls(name: str):
    if name not in {p["name"] for p in service.list_projects()}:
        raise RequestError("no such project")
    if running(service.scanner.watch(name)["status"]):
        raise RequestError("a scan is running")
    allow_start(name)
    threading.Thread(target=service.write_calls, args=(name,), daemon=True).start()
    time.sleep(0.5)
    return RedirectResponse(f"/projects/{name}", 303)


@app.post("/projects/{name}/plan", dependencies=[Depends(reviewer)])
def make_plan(name: str):
    if not service.scanner.results(name):
        raise RequestError("scan the project first")
    if running(service.scanner.watch(name)["status"]) or service.has_open_run(name):
        raise RequestError("a scan or a migration is open")
    allow_start(name)
    threading.Thread(target=service.plans.make, args=(name,), daemon=True).start()
    time.sleep(0.5)
    return RedirectResponse(f"/projects/{name}", 303)


@app.post("/projects/{name}/plan/next", dependencies=[Depends(reviewer)])
def next_step(name: str):
    allow_start(name)
    if not (run_id := service.continue_plan(name)):
        raise RequestError("no step is left to start")
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.post("/projects/{name}/plan/pull-request", dependencies=[Depends(reviewer)])
def plan_pull_request(name: str):
    service.open_plan_pull_request(name)
    return RedirectResponse(f"/projects/{name}", 303)


@app.post("/projects/{name}/watch", dependencies=[Depends(reviewer)])
def watch(name: str, on: bool = Form(False)):
    if name not in {p["name"] for p in service.list_projects()}:
        raise RequestError("no such project")
    service.scanner.set_watch(name, DAY_S if on else 0)
    return RedirectResponse(f"/projects/{name}", 303)


@app.post("/projects/{name}/pulls", dependencies=[Depends(reviewer)])
def check_pulls(name: str):
    repository = service.repository(name)
    if running(service.pulls.watch(repository)["status"]):
        raise RequestError("a check is running")
    allow_start(name)
    threading.Thread(target=service.pulls.check_all, args=(repository, name), daemon=True).start()
    time.sleep(0.5)
    return RedirectResponse(f"/projects/{name}", 303)


@app.post("/projects/{name}/pulls/watch", dependencies=[Depends(reviewer)])
def watch_pulls(name: str, on: bool = Form(False)):
    repository = service.repository(name)
    service.pulls.set_watch(repository, name, HOUR_S if on else 0)
    if on:
        threading.Thread(target=service.pulls.check_all, args=(repository, name, True), daemon=True).start()
        time.sleep(0.5)
    return RedirectResponse(f"/projects/{name}", 303)


@app.post("/projects/{name}/pulls/{number}/comment", dependencies=[Depends(reviewer)])
def comment_pull(name: str, number: int):
    service.pulls.comment(service.repository(name), number)
    return RedirectResponse(f"/projects/{name}", 303)


@app.post("/runs", dependencies=[Depends(reviewer)])
def start(project: str = Form(), notes: str = Form(""), dependency: str = Form(""), scope: str = Form("")):
    allow_start(project)
    return RedirectResponse(f"/runs/{service.start(project, notes, dependency, scope)}", 303)


@app.get("/runs/{run_id}", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def run_page(request: Request, run_id: str):
    run = service.get_run(run_id)
    review = service.review(run_id) if run["status"] in (*REVIEWABLE, "applied", "rejected", "undone") else None
    events = service.trace(run_id)
    checks = [e for e in events if e["event"] == "verify"]
    return templates.TemplateResponse(request, "run.html", {
        "run": run, "project": service.run_spec(run), "pull_request": service.pull_request(run_id), "can_undo": run["status"] == "applied" and service.can_undo(run), "events": views.prepare(events), "progress": views.progress(events),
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
    allow_start()
    form = await request.form()
    choices = {k.removeprefix("change_"): str(v) for k, v in form.items() if k.startswith("change_")}
    service.send_back(run_id, str(form.get("token", "")), choices, str(form.get("instruction", "")), "strict_errors" in form)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.post("/runs/{run_id}/undo", dependencies=[Depends(reviewer)])
def undo(run_id: str):
    service.undo(run_id)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.post("/runs/{run_id}/pull-request", dependencies=[Depends(reviewer)])
def pull_request(run_id: str):
    service.open_pull_request(run_id)
    return RedirectResponse(f"/runs/{run_id}", 303)


@app.get("/activity", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def activity_page(request: Request):
    return templates.TemplateResponse(request, "activity.html", {"events": service.activity.recent(), "operation": service.activity.operation(),
                                                                 "alerts": bool(os.environ.get("ALERT_WEBHOOK_URL"))})


@app.get("/costs", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def costs_page(request: Request):
    return templates.TemplateResponse(request, "costs.html", {"sessions": service.costs.sessions(), "summary": service.costs.summary()})


@app.get("/memory", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def memory_page(request: Request):
    return templates.TemplateResponse(request, "memory.html", {"examples": service.memory.all(), "decisions": service.memory.decisions()})


@app.get("/security", response_class=HTMLResponse, dependencies=[Depends(reviewer)])
def security_page(request: Request):
    inside = views.refusals(service.list_runs(), service.trace)
    outside = [{**e, "guardrail": "Web page"} for e in service.activity.refused()]
    events = sorted([*inside, *outside], key=lambda e: -e["at"])
    return templates.TemplateResponse(request, "security.html", {"events": events[:300], "counts": Counter(e["guardrail"] for e in events)})
