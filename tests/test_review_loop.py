"""The reviewer's decisions drive the agent. The model and the sandbox are replaced; the graph and its checkpoints are real."""
import json

import pytest
from langgraph.types import Command

from app.agent import graph
from app.execution.changes import describe, digest, field, group
from app.memory.experience_store import ExperienceStore, signature

SPEC = {"dependency": "pydantic", "from_version": "1.10.27", "to_version": "2.14.4", "editable": ["shop/"]}
OLD = {"output": {"total": 1}, "exception": None}
NEW = {"output": {"total": "1"}, "exception": None}


@pytest.fixture
def run(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    for path, text in {"shop/a.py": "x = 1\n", "requirements.txt": "pydantic==1.10.27\n"}.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)
    prompts = []

    def profile(env, files, calls):
        fixed = "fixed" in files["shop/a.py"] or env == "from_version"
        code = {"output": None, "exception": "E", "errors": [{"loc": [], "type": env, "msg": ""}]}
        return {c["id"]: code if c["call"].endswith("reject") else OLD if fixed else NEW for c in calls}

    def generate(system, prompt, schema):
        prompts.append(json.loads(prompt))
        obeys = prompts[-1]["reviewer_instructions"]
        changes = not obeys or "change totals" in obeys[-1]
        edit = graph.FileEdit(path="shop/a.py", content=f"x = {len(prompts) + 1}\n" if changes else "fixed = 1\n")
        done = obeys and "once" in obeys[-1] and "x = " in prompts[-1]["files"]["shop/a.py"]
        return (graph.Proposal(lesson_decisions=[], diagnosis="", plan=["p"], fixes=[], edits=[] if done else [edit]),
                {"input_tokens": 1, "output_tokens": 1})

    monkeypatch.setattr(graph.sandbox, "environment", lambda spec, version: version)
    monkeypatch.setattr(graph.sandbox, "profile", profile)
    monkeypatch.setattr(graph.sandbox, "run_tests", lambda env, files: {"ok": True, "passed": 3, "output": ""})
    monkeypatch.setattr(graph.llm, "use_tools", lambda *a: [])
    monkeypatch.setattr(graph.llm, "generate", generate)
    memory = ExperienceStore(tmp_path / "memory.db")

    def start(name="run", command=None, instruction_first=False):
        if instruction_first:
            start()
            return start(command=back(instruction="keep totals as numbers"))
        (tmp_path / name).mkdir(exist_ok=True)
        corpus = [{"id": "a", "call": "shop.a:total", "args": []}, {"id": "b", "call": "shop.a:reject", "args": []}]
        return graph.Migration(repo, SPEC, corpus, tmp_path / name, memory).run(tmp_path / "state.db", command)

    start.prompts, start.memory, start.folder = prompts, memory, tmp_path
    return start


def back(accepted=(), instruction=""):
    return Command(resume={"accepted": [], "kept": [], "differences": [d for c in accepted for d in c["differences"]], "instruction": instruction})


def test_accepting_the_remaining_changes_verifies_the_patch_without_the_model(run):
    assert run() == "needs_review" and len(run.prompts) == graph.MAX_ATTEMPTS
    changes = json.loads((run.folder / "run" / "best.json").read_text())
    assert [(c["text"], c["field"]) for c in changes] == [("Type changes: int to str", "total")]
    assert run(command=back(changes)) == "awaiting_approval"
    assert len(run.prompts) == graph.MAX_ATTEMPTS


def test_an_instruction_gives_the_agent_new_attempts(run):
    run()
    assert run(command=back(instruction="keep totals as numbers")) == "awaiting_approval"
    assert run.prompts[-1]["reviewer_instructions"] == ["keep totals as numbers"]
    # A verified patch can be sent back too.
    assert run(command=back(instruction="use a shorter name")) == "awaiting_approval"
    assert run.prompts[-1]["reviewer_instructions"][-1] == "use a shorter name"


def test_behavior_changed_on_instruction_is_shown_for_a_decision(run):
    run()
    run(command=back(instruction="keep totals as numbers"))
    assert run(command=back(instruction="change totals to text")) == "needs_review"
    changes = json.loads((run.folder / "run" / "best.json").read_text())
    assert run(command=back(changes)) == "awaiting_approval"


def test_the_agent_asks_when_it_has_followed_the_instruction(run):
    run()
    run(command=back(instruction="keep totals as numbers"))
    before = len(run.prompts)
    assert run(command=back(instruction="change totals to text once")) == "needs_review"
    assert len(run.prompts) == before + 2 and '"nothing_to_change"' in (run.folder / "run" / "trace.jsonl").read_text()


def test_error_details_become_binding_when_the_reviewer_says_so(run):
    assert run(instruction_first=True) == "awaiting_approval"  # changed error codes alone are a warning
    command = back()
    command.resume["strict_errors"] = True
    assert run(command=command) == "needs_review"
    assert json.loads((run.folder / "run" / "best.json").read_text())[0]["signature"] == "error_details"


def test_an_upgrade_that_changes_nothing_needs_no_model(run, monkeypatch):
    monkeypatch.setattr(graph.sandbox, "profile", lambda env, files, calls: {c["id"]: OLD for c in calls})
    monkeypatch.setattr(graph.llm, "use_tools", None)
    assert run() == "awaiting_approval" and run.prompts == []


def test_earlier_decisions_ask_the_reviewer_early_but_accept_nothing(run):
    run()
    run.memory.decide(SPEC, "shop", json.loads((run.folder / "run" / "best.json").read_text()), "accept")
    run.prompts.clear()
    assert run("second") == "needs_review" and run.prompts == []
    assert ExperienceStore(run.memory.path).accepted_before(SPEC)  # survives a restart
    assert not run.memory.accepted_before({**SPEC, "to_version": "3"})


def test_accepting_one_difference_does_not_accept_another():
    one = {"case": "a", "path": "output.total", "kind": "type_mismatch", "before": 1, "after": "1"}
    assert digest(one) != digest({**one, "after": "2"}) and digest(one) == digest({**one, "signature": "x"})


def test_changes_are_named_for_the_reviewer():
    failure = {"case": "a", "path": "", "kind": "exception_change", "before": {"exception": None}, "after": {
        "exception": "ValidationError", "detail": "[type=string_type", "errors": [{"loc": ["_links", "href", "0"]}]}}
    failure["signature"] = signature(failure)
    assert field(failure) == "href" and describe(failure["signature"]) == "Worked before, now fails: ValidationError (string_type)"
    assert len(group([failure, {**failure, "case": "b"}])[0]["differences"]) == 2


def test_a_run_without_model_credit_can_continue_later(run, monkeypatch):
    working = graph.llm.generate, graph.llm.use_tools

    def no_credit(*_):
        raise graph.llm.ModelUnavailable("no credit")

    monkeypatch.setattr(graph.llm, "generate", no_credit)
    monkeypatch.setattr(graph.llm, "use_tools", no_credit)
    assert run() == "needs_review"  # the reviewer sees what the bare upgrade changes
    monkeypatch.setattr(graph.llm, "generate", working[0])
    monkeypatch.setattr(graph.llm, "use_tools", working[1])
    assert run(command=back(instruction="keep totals as numbers")) == "awaiting_approval"
