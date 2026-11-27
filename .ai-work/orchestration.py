"""Roles and dependency rules for the shared-checkout orchestration layer."""

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import re


@dataclass(frozen=True)
class Role:
    title: str
    access: str
    outcomes: tuple[str, ...]
    requires_revision: bool = False


ROLES = {
    "a": Role("Planner / BA / lead", "control", ()),
    "b": Role("Coder", "exclusive", ("done", "blocked")),
    "c": Role("Audit / acceptance", "exclusive", ("pass", "fail", "blocked"), True),
    "research": Role("Code and requirements research", "read", ("done", "blocked")),
    "ux": Role("UI/UX specification", "read", ("done", "blocked")),
    "review": Role("Code review", "read", ("pass", "fail", "blocked"), True),
    "test": Role("Test runner", "exclusive", ("pass", "fail", "blocked"), True),
    "docs": Role("Documentation draft", "read", ("done", "blocked")),
    "task-audit": Role("Task brief audit", "read", ("pass", "fail", "blocked")),
    "security": Role("Defensive security review", "read", ("pass", "fail", "blocked"), True),
    "lint": Role("Lint and type checking", "exclusive", ("pass", "fail", "blocked"), True),
}
ROLE_PRESETS = {"specialist": ROLES["research"], "reviewer": ROLES["review"], "tester": ROLES["test"]}
SUCCESS = ("done", "pass")
IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
MAX_STAGES = 32


def load_plan(path):
    path = Path(path)
    plan = json.loads(path.read_text(encoding="utf-8-sig"))
    stages = validate(plan)
    for stage in stages:
        source = path.parent / stage["brief"]
        stage["brief"] = source.read_text(encoding="utf-8-sig")
    return plan


def validate(plan, roles=None):
    if not isinstance(plan, dict):
        raise ValueError("expected a workflow object")
    stages = plan.get("stages")
    if not isinstance(stages, list) or not 1 <= len(stages) <= MAX_STAGES:
        raise ValueError(f"workflow requires 1 to {MAX_STAGES} stages")
    seen = set()
    for stage in stages:
        if not isinstance(stage, dict):
            raise ValueError("expected a workflow stage object")
        name = stage.get("id")
        if not isinstance(name, str) or not IDENTIFIER.fullmatch(name) or name in seen:
            raise ValueError("stage IDs must be unique, short identifiers")
        seen.add(name)
        role = stage.get("role")
        if not isinstance(role, str) or role == "a" or (roles is not None and role not in roles):
            raise ValueError(f"stage {name} must use a worker role")
        brief = stage.get("brief")
        if not isinstance(brief, str) or not brief.strip():
            raise ValueError(f"stage {name} requires a brief")
        deps = stage.get("needs", [])
        if not isinstance(deps, list) or not all(isinstance(dep, str) for dep in deps):
            raise ValueError(f"stage {name} needs a list of dependencies")
        if len(set(deps)) != len(deps):
            raise ValueError(f"stage {name} has duplicate dependencies")
        revision = stage.get("revision_from")
        if "readback" in stage and type(stage["readback"]) is not bool:
            raise ValueError(f"stage {name} readback must be true or false")
        if revision is not None and revision not in deps:
            raise ValueError(f"stage {name} must depend directly on its revision source")
        if roles is not None:
            verifier = roles[role].requires_revision
            if revision is not None and not verifier:
                raise ValueError(f"stage {name} cannot select a revision")
            if verifier and revision is None:
                raise ValueError(f"stage {name} requires revision_from")
    graph = {stage["id"]: set(stage.get("needs", [])) for stage in stages}
    if any(dependency not in seen for deps in graph.values() for dependency in deps):
        raise ValueError("workflow references an unknown dependency")
    stages_by_name = {stage["id"]: stage for stage in stages}
    for stage in stages:
        source = stage.get("revision_from")
        if source and stages_by_name[source]["role"] != "b":
            raise ValueError("a revision source must be a B stage")
    try:
        list(TopologicalSorter(graph).static_order())
    except CycleError as error:
        raise ValueError("workflow contains a dependency cycle") from error
    return stages
