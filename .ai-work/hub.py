#!/usr/bin/env python3
"""Local task hub and terminal client for a shared project."""

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from orchestration import ROLES, ROLE_PRESETS, SUCCESS, Role, load_plan, validate


HERE = Path(__file__).resolve().parent
RUNTIME = HERE / "runtime"
PORT = 8765
LIMIT = 512 * 1024
LEASE = "claim_token"
LEGACY_AGENT = "legacy"
READBACK_STATES = ("awaiting-readback", "awaiting-approval", "approved")
DIMENSIONS = {"correctness": 40, "evidence": 30, "scope": 20, "handoff": 10}
SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    worker TEXT NOT NULL,
    brief TEXT NOT NULL,
    parent TEXT REFERENCES tasks(id),
    state TEXT NOT NULL DEFAULT 'queued',
    claim_token TEXT,
    outcome TEXT,
    revision TEXT,
    report TEXT,
    created_at REAL NOT NULL,
    claimed_at REAL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_audit_per_handoff
ON tasks(parent) WHERE parent IS NOT NULL;
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT NOT NULL REFERENCES tasks(id),
    kind TEXT NOT NULL,
    created_at REAL NOT NULL,
    outcome TEXT,
    revision TEXT,
    report TEXT
);
CREATE TABLE IF NOT EXISTS agents (
    role TEXT PRIMARY KEY,
    profile TEXT NOT NULL,
    last_seen REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS agent_sessions (
    role TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    profile TEXT NOT NULL,
    last_seen REAL NOT NULL,
    token_digest TEXT,
    PRIMARY KEY(role, agent_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS unique_named_agent
ON agent_sessions(agent_id) WHERE agent_id <> 'legacy';
CREATE TABLE IF NOT EXISTS scores (
    task_id TEXT PRIMARY KEY REFERENCES tasks(id),
    score TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS workflows (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS custom_roles (
    name TEXT PRIMARY KEY,
    definition TEXT NOT NULL,
    token_digest TEXT NOT NULL UNIQUE
);
"""
TASK_FIELDS = {
    "kind": "TEXT NOT NULL DEFAULT 'delivery'",
    "profile": "TEXT",
    "audit_brief": "TEXT",
    "workflow": "TEXT",
    "stage": "TEXT",
    "dependencies": "TEXT NOT NULL DEFAULT '[]'",
    "revision_source": "TEXT",
    "target_agent": "TEXT",
    "claimed_by": "TEXT",
    "requires_readback": "INTEGER NOT NULL DEFAULT 0",
    "readback": "TEXT",
    "review_note": "TEXT",
    "capability_hints": "TEXT NOT NULL DEFAULT '{}'",
}
EVENT_FIELDS = {"actor_role": "TEXT", "actor_agent": "TEXT"}


class Rejected(Exception):
    pass


def must(condition, message):
    if not condition:
        raise Rejected(message)


def required(data, field):
    value = data.get(field)
    must(isinstance(value, str) and value.strip(), f"{field} is required")
    return value


def task_id(value):
    must(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", value),
         "use 1 to 80 letters, digits, dashes or underscores for the task ID")
    return value


def row_for(db, ident):
    row = db.execute("SELECT * FROM tasks WHERE id = ?", (ident,)).fetchone()
    must(row is not None, f"unknown task: {ident}")
    return row


def public(row, include_content=False):
    fields = ("id", "worker", "parent", "workflow", "stage", "kind", "state", "outcome", "revision",
              "created_at", "claimed_at", "target_agent", "claimed_by", "requires_readback")
    if include_content:
        fields += ("brief", "report", "readback", "review_note")
    result = {key: row[key] for key in fields}
    result["requires_readback"] = bool(result["requires_readback"])
    return result


def event(db, ident, kind, outcome=None, revision=None, report=None, actor=(None, None)):
    db.execute("""
        INSERT INTO events(task_id, kind, created_at, outcome, revision, report, actor_role, actor_agent)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (ident, kind, time.time(), outcome, revision, report, *actor))


def names_list(data, field):
    items = data.get(field)
    if items is None:
        return []
    must(isinstance(items, list) and len(items) <= 32
         and all(isinstance(item, str) and 0 < len(item.strip()) <= 100 for item in items),
         f"invalid {field}")
    return list(dict.fromkeys(item.strip() for item in items))


def session(db, role, agent):
    return db.execute("SELECT * FROM agent_sessions WHERE role = ? AND agent_id = ?",
                      (role, agent)).fetchone()


def dispatch_preferences(db, role, data):
    target = data.get("for_agent")
    if target is not None:
        must(isinstance(target, str) and target != LEGACY_AGENT and session(db, role, target),
             "target agent must be a named session registered for this role")
    readback = data.get("readback", False)
    must(type(readback) is bool, "readback must be true or false")
    hints = {field: names_list(data, field) for field in ("skills", "mcps")}
    return target, readback, json.dumps(hints)


def capability_plan(row):
    hints = json.loads(row["capability_hints"])
    profile = json.loads(row["profile"]) if row["profile"] else {}
    return {
        field: {
            "available": profile.get(field, []),
            "suggested": [name for name in hints.get(field, []) if name in profile.get(field, [])],
            "unavailable_hints": [name for name in hints.get(field, []) if name not in profile.get(field, [])],
        }
        for field in ("skills", "mcps")
    }


def submit(db, roles, role, agent, data):
    must(role == "a", "only A can submit tasks")
    ident = task_id(data.get("id"))
    worker = data.get("worker")
    kind = "calibration" if data.get("calibration") is True else "delivery"
    eligible = set(roles) - {"a"} if kind == "calibration" else {"b", "c"}
    must(isinstance(worker, str) and worker in eligible, "invalid role for this task")
    parent = data.get("parent")
    if worker == "c" and kind == "delivery":
        source = row_for(db, task_id(parent))
        must(source["worker"] == "b" and source["state"] == "completed"
             and source["kind"] == "delivery",
             "C needs a completed B handoff")
        must(not db.execute("SELECT 1 FROM tasks WHERE parent = ?", (parent,)).fetchone(),
             "this handoff already has an audit")
    else:
        must(parent is None, "parent is only used for delivery audits")
    audit_brief = data.get("audit_brief")
    if audit_brief is not None:
        must(worker == "b" and kind == "delivery", "only a B delivery can have an automatic audit")
        audit_brief = required(data, "audit_brief")
        task_id(ident + "-QA")
    collision = db.execute("""
        SELECT 1 FROM tasks WHERE id = ?
        OR (id || '-QA' = ? AND audit_brief IS NOT NULL)
        OR (id = ? || '-QA' AND ? IS NOT NULL)
    """, (ident, ident, ident, audit_brief)).fetchone()
    must(not collision,
         "task ID already exists")
    target, readback, hints = dispatch_preferences(db, worker, data)
    db.execute("""
        INSERT INTO tasks(id, worker, brief, parent, kind, audit_brief, created_at,
                          target_agent, requires_readback, capability_hints)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (ident, worker, required(data, "brief"), parent, kind, audit_brief, time.time(),
          target, readback, hints))
    event(db, ident, "queued", actor=(role, agent))
    return public(row_for(db, ident))


def submit_workflow(db, roles, role, agent, data):
    must(role == "a", "only A can submit workflows")
    ident = task_id(data.get("id"))
    plan = data.get("plan")
    stages = validate(plan, roles)
    names = {stage["id"]: task_id(f"{ident}-{stage['id']}") for stage in stages}
    must(not db.execute("SELECT 1 FROM workflows WHERE id = ?", (ident,)).fetchone(),
         "workflow ID already exists")
    for name in names.values():
        must(not db.execute("""
            SELECT 1 FROM tasks WHERE id = ? OR (id || '-QA' = ? AND audit_brief IS NOT NULL)
        """, (name, name)).fetchone(), f"task ID already exists: {name}")
    title = required(plan, "title")
    db.execute("INSERT INTO workflows(id, title, created_at) VALUES (?, ?, ?)", (ident, title, time.time()))
    for stage in stages:
        name = stage["id"]
        deps = [names[dependency] for dependency in stage.get("needs", [])]
        source = names.get(stage.get("revision_from"))
        target, readback, hints = dispatch_preferences(db, stage["role"], stage)
        db.execute("""
            INSERT INTO tasks(id, worker, brief, kind, workflow, stage, dependencies, revision_source,
                              created_at, target_agent, requires_readback, capability_hints)
            VALUES (?, ?, ?, 'workflow', ?, ?, ?, ?, ?, ?, ?, ?)
        """, (names[name], stage["role"], stage["brief"], ident, name, json.dumps(deps),
              source, time.time(), target, readback, hints))
        event(db, names[name], "queued", actor=(role, agent))
    return workflow_status(db, role, {"id": ident})


def waiting_on(db, row):
    return [ident for ident in json.loads(row["dependencies"])
            if row_for(db, ident)["outcome"] not in SUCCESS]


def workflow_status(db, role, data):
    must(role == "a", "only A can read the full workflow")
    ident = task_id(data.get("id"))
    workflow = db.execute("SELECT * FROM workflows WHERE id = ?", (ident,)).fetchone()
    must(workflow is not None, f"unknown workflow: {ident}")
    stages = [{**public(row), "waiting_on": waiting_on(db, row)} for row in db.execute(
        "SELECT * FROM tasks WHERE workflow = ? ORDER BY created_at, id", (ident,))]
    return {**dict(workflow), "stages": stages}


def may_execute(db, roles, role):
    active = db.execute("""
        SELECT worker, state FROM tasks WHERE state IN ('running', 'blocked')
    """).fetchall()
    if any(roles[item["worker"]].access == "exclusive" for item in active):
        return False
    if roles[role].access == "exclusive" and any(item["state"] == "running" for item in active):
        return False
    if role == "b" and db.execute("""
        SELECT 1 FROM tasks AS code
        WHERE code.worker = 'b' AND code.kind = 'delivery' AND code.state = 'completed'
        AND NOT EXISTS (
            SELECT 1 FROM tasks AS audit
            WHERE audit.parent = code.id AND audit.state = 'completed'
        )
    """).fetchone():
        return False
    if role == "b" and any(not waiting_on(db, item) for item in db.execute("""
        SELECT * FROM tasks
        WHERE state IN ('queued', 'awaiting-readback', 'awaiting-approval', 'approved')
        AND revision_source IS NOT NULL
    """)):
        return False
    return True


def claim(db, roles, role, agent):
    must(role != "a", "only worker roles claim tasks")
    if db.execute("""
        SELECT 1 FROM tasks WHERE worker = ? AND claimed_by = ?
        AND state IN ('running', 'blocked', 'awaiting-readback', 'awaiting-approval')
    """, (role, agent)).fetchone():
        return None
    candidates = db.execute("""
        SELECT * FROM tasks WHERE worker = ? AND (
            (state = 'queued' AND (target_agent IS NULL OR target_agent = ?))
            OR (state = 'approved' AND claimed_by = ?)
        ) ORDER BY state <> 'approved', created_at, id
    """, (role, agent, agent)).fetchall()
    if not candidates:
        return None
    can_execute = may_execute(db, roles, role)
    row = None
    for candidate in candidates:
        if waiting_on(db, candidate):
            continue
        needs_review = candidate["state"] == "queued" and candidate["requires_readback"]
        if needs_review or can_execute:
            row = candidate
            break
        if candidate["state"] == "approved":
            return None
    if row is None:
        return None
    ident = row["id"]
    token = "claim_" + secrets.token_urlsafe(24)
    entry = session(db, role, agent)
    if row["kind"] == "calibration":
        must(entry is not None, "register your current model and tools with connect before calibration")
    state = "awaiting-readback" if needs_review else "running"
    db.execute("""
        UPDATE tasks SET state = ?, claim_token = ?, claimed_at = ?, profile = ?, claimed_by = ?
        WHERE id = ?
    """, (state, token, time.time(), entry["profile"] if entry else None, agent, ident))
    event(db, ident, "readback-requested" if needs_review else "claimed", actor=(role, agent))
    current = row_for(db, ident)
    result = public(current, include_content=True)
    result[LEASE] = token
    result["phase"] = "readback" if needs_review else "execute"
    result["capabilities"] = capability_plan(current)
    source = row["parent"] or row["revision_source"]
    if source:
        result["handoff"] = public(row_for(db, source), include_content=True)
    if row["workflow"]:
        result["inputs"] = [public(row_for(db, ident), include_content=True)
                            for ident in json.loads(row["dependencies"])]
    definition = custom_definition(db, role)
    if definition:
        result["role_definition"] = definition
    return result


def verify_claim(row, role, agent, data):
    must(row["worker"] == role, "only the assigned worker role can report this task")
    must(row["claimed_by"] == agent, "only the agent that claimed this task can report it")
    token = required(data, LEASE)
    must(row[LEASE] is not None and hmac.compare_digest(token.encode(), row[LEASE].encode()),
         "claim token is stale or invalid")


def complete(db, roles, role, agent, data):
    ident = task_id(data.get("id"))
    row = row_for(db, ident)
    verify_claim(row, role, agent, data)
    must(row["state"] not in READBACK_STATES, "readback approval and an execute claim are required")
    report = required(data, "report")
    outcome = data.get("outcome")
    allowed = roles[role].outcomes
    must(outcome in allowed, f"expected one of: {', '.join(allowed)}")
    revision = (required(data, "revision")
                if role == "b" and row["kind"] != "calibration" and outcome == "done" else None)
    source = row["parent"] or row["revision_source"]
    if source and outcome in ("pass", "fail"):
        revision = required(data, "revision")
        parent = row_for(db, source)
        must(revision == parent["revision"], "audit revision must match B's handoff")
    state = "blocked" if outcome == "blocked" else "completed"
    if row["state"] != "running":
        must(row["state"] == state and row["outcome"] == outcome
             and row["revision"] == revision and row["report"] == report,
             "the claim already has a different report")
        return public(row)
    db.execute("UPDATE tasks SET state = ?, outcome = ?, revision = ?, report = ? WHERE id = ?",
               (state, outcome, revision, report, ident))
    event(db, ident, state, outcome, revision, report, actor=(role, agent))
    if outcome == "done" and row["audit_brief"]:
        audit_id = ident + "-QA"
        db.execute("""
            INSERT INTO tasks(id, worker, brief, parent, created_at)
            VALUES (?, 'c', ?, ?, ?)
        """, (audit_id, row["audit_brief"], ident, time.time()))
        event(db, audit_id, "queued", actor=(role, agent))
    return public(row_for(db, ident))


def recover(db, role, agent, data):
    must(role == "a", "only A can recover a task")
    ident = task_id(data.get("id"))
    row = row_for(db, ident)
    must(row["state"] in ("running", "blocked", *READBACK_STATES),
         "recover only an active or blocked task")
    must(data.get("confirmed") is True, "confirm the previous worker has stopped")
    replacement = data.get("brief")
    if replacement is None:
        replacement = row["brief"]
    else:
        replacement = required(data, "brief")
    db.execute("""
        UPDATE tasks SET state = 'queued', claim_token = NULL, claimed_at = NULL, brief = ?,
                         outcome = NULL, revision = NULL, report = NULL, profile = NULL,
                         claimed_by = NULL, readback = NULL
        WHERE id = ?
    """, (replacement, ident))
    event(db, ident, "requeued", actor=(role, agent))
    return public(row_for(db, ident))


def submit_readback(db, role, agent, data):
    ident = task_id(data.get("id"))
    row = row_for(db, ident)
    verify_claim(row, role, agent, data)
    report = required(data, "report")
    if row["state"] == "awaiting-approval" and row["readback"] == report:
        return visible(db, role, ident)
    must(row["state"] == "awaiting-readback", "task is not waiting for a readback")
    db.execute("UPDATE tasks SET state = 'awaiting-approval', readback = ? WHERE id = ?",
               (report, ident))
    event(db, ident, "readback-submitted", report=report, actor=(role, agent))
    return visible(db, role, ident)


def readback_event(db, row):
    if row["readback"] is None:
        return None
    return db.execute("""
        SELECT MAX(seq) FROM events WHERE task_id = ? AND kind = 'readback-submitted'
    """, (row["id"],)).fetchone()[0]


def review_readback(db, role, agent, data):
    must(role == "a", "only A can review a readback")
    ident = task_id(data.get("id"))
    row = row_for(db, ident)
    decision, note = data.get("decision"), required(data, "note")
    replacement = data.get("brief")
    must(decision in ("approve", "revise"), "use approve or revise")
    expected = data.get("readback_event")
    must(type(expected) is int and expected > 0, "specify the readback event you reviewed")
    must(expected == readback_event(db, row), "readback changed; use show and review the current event")
    if row["state"] == "approved" and decision == "approve" and row["review_note"] == note:
        return public(row)
    must(row["state"] == "awaiting-approval", "task has no readback waiting for review")
    if decision == "approve":
        must(replacement is None, "a changed brief requires a fresh readback")
        db.execute("UPDATE tasks SET state = 'approved', review_note = ? WHERE id = ?", (note, ident))
    else:
        brief = row["brief"] if replacement is None else required(data, "brief")
        db.execute("""
            UPDATE tasks SET state = 'queued', brief = ?, review_note = ?, readback = NULL,
                claim_token = NULL, claimed_at = NULL, claimed_by = NULL, profile = NULL WHERE id = ?
        """, (brief, note, ident))
    event(db, ident, f"readback-{decision}", report=note, actor=(role, agent))
    return public(row_for(db, ident))


def retarget(db, role, agent, data):
    must(role == "a", "only A can retarget a task")
    ident = task_id(data.get("id"))
    row = row_for(db, ident)
    must(row["state"] == "queued", "recover an active task before retargeting it")
    target, _, _ = dispatch_preferences(db, row["worker"], data)
    db.execute("UPDATE tasks SET target_agent = ? WHERE id = ?", (target, ident))
    event(db, ident, "retargeted", report=target or "role pool", actor=(role, agent))
    return public(row_for(db, ident))


def visible(db, role, ident):
    row = row_for(db, ident)
    must(role == "a" or role == row["worker"], "task is outside your role")
    return {**public(row, include_content=True), "readback_event": readback_event(db, row)}


def custom_definition(db, role):
    row = db.execute("SELECT definition FROM custom_roles WHERE name = ?", (role,)).fetchone()
    return json.loads(row["definition"]) if row else None


def role_definitions(db):
    return {row["name"]: json.loads(row["definition"])
            for row in db.execute("SELECT name, definition FROM custom_roles")}


def role_catalog(definitions):
    roles = dict(ROLES)
    for name, definition in definitions.items():
        preset = ROLE_PRESETS[definition["preset"]]
        roles[name] = Role(definition["title"], preset.access, preset.outcomes, preset.requires_revision)
    return roles


def token_digest(header):
    return hashlib.sha256(header).hexdigest()


def create_role(db, roles, role, data):
    must(role == "a", "only A can create roles")
    name = required(data, "name")
    must(re.fullmatch(r"[a-z][a-z0-9_-]{1,31}", name),
         "role names need 2 to 32 lowercase letters, digits, dashes or underscores")
    must(name not in ROLES, "built-in role names are reserved")
    definition = {field: required(data, field).strip()
                  for field in ("title", "preset", "reason", "deliverable", "instructions")}
    must(definition["preset"] in ROLE_PRESETS, "invalid role preset")
    limits = {"title": 100, "reason": 1000, "deliverable": 1000, "instructions": 8000}
    must(all(len(definition[field]) <= limit for field, limit in limits.items()),
         "role definition is too long")
    existing = custom_definition(db, name)
    must(existing is None or existing == definition, "role already exists with a different definition")
    credentials = token_file(name)
    if existing is None:
        title = " ".join(definition["title"].casefold().split())
        must(not any(" ".join(detail.title.casefold().split()) == title for detail in roles.values()),
             "a role with this title already exists")
        credentials.parent.mkdir(mode=0o700, exist_ok=True)
        token = secrets.token_urlsafe(32)
        must(write_new_file(credentials, token + "\n"),
             f"credential file already exists for an unregistered role: {credentials}")
        digest = token_digest(f"Bearer {token}".encode())
        db.execute("INSERT INTO custom_roles(name, definition, token_digest) VALUES (?, ?, ?)",
                   (name, json.dumps(definition), digest))
    return {"role": name, "preset": definition["preset"], "credential_file": str(credentials)}


def connect(db, role, agent, existing, data):
    profile = {field: required(data, field) for field in ("client", "model")}
    for field in ("tools", "skills", "mcps"):
        profile[field] = sorted(names_list(data, field))
    must(all(len(profile[field]) <= 160 for field in ("client", "model")), "profile too long")
    serialized = json.dumps(profile, sort_keys=True)
    if existing and existing["profile"] != serialized:
        active = db.execute("""
            SELECT 1 FROM tasks WHERE worker = ? AND claimed_by = ?
            AND state IN ('running', 'blocked', 'awaiting-readback', 'awaiting-approval', 'approved')
        """, (role, agent)).fetchone()
        must(not active, "finish or recover this agent's active task before changing its profile")
    credentials = None
    digest = None
    if agent != LEGACY_AGENT:
        credentials = agent_token_file(agent)
        if existing is None:
            credentials.parent.mkdir(mode=0o700, exist_ok=True)
            token = secrets.token_urlsafe(32)
            must(write_new_file(credentials, token + "\n"),
                 f"credential file already exists for an unregistered agent: {credentials}")
            digest = token_digest(token.encode())
    db.execute("""
        INSERT INTO agent_sessions(role, agent_id, profile, last_seen, token_digest) VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(role, agent_id) DO UPDATE SET profile = excluded.profile, last_seen = excluded.last_seen
    """, (role, agent, serialized, time.time(), digest))
    result = {"role": role, "agent_id": agent, "profile": profile}
    if credentials:
        result["agent_credential_file"] = str(credentials)
    return result


def score(db, role, data):
    must(role == "a", "only A can record calibration scores")
    ident = task_id(data.get("id"))
    row = row_for(db, ident)
    must(row["kind"] == "calibration" and row["state"] == "completed" and row["profile"],
         "score a completed calibration with a recorded profile")
    ratings = {name: data.get(name) for name in DIMENSIONS}
    must(all(type(value) is int and 0 <= value <= 5 for value in ratings.values()),
         "each rating must be an integer from 0 to 5")
    total = sum(ratings[name] * weight for name, weight in DIMENSIONS.items()) // 5
    finished = db.execute("""
        SELECT created_at FROM events WHERE task_id = ? AND kind = 'completed'
        ORDER BY seq DESC LIMIT 1
    """, (ident,)).fetchone()["created_at"]
    result = {
        "task": ident, "role": row["worker"], "agent_id": row["claimed_by"],
        "profile": json.loads(row["profile"]),
        "ratings": ratings, "total": total, "notes": required(data, "notes"),
        "elapsed_seconds": round(finished - row["claimed_at"], 2),
    }
    db.execute("""
        INSERT INTO scores(task_id, score) VALUES (?, ?)
        ON CONFLICT(task_id) DO UPDATE SET score = excluded.score
    """, (ident, json.dumps(result)))
    return result


def dispatch(db, role, agent, entry, action, data):
    definitions = role_definitions(db)
    roles = role_catalog(definitions)
    if action == "role-create":
        return create_role(db, roles, role, data)
    if action == "role-info":
        name = required(data, "name")
        must(name in roles, "unknown role")
        detail = roles[name]
        return {**definitions.get(name, {}), "title": detail.title, "access": detail.access,
                "outcomes": detail.outcomes}
    if action == "roles":
        return {name: {"title": detail.title, "access": detail.access, "outcomes": detail.outcomes,
                       "custom": name in definitions}
                for name, detail in roles.items()}
    if action == "workflow":
        return submit_workflow(db, roles, role, agent, data)
    if action == "workflow-status":
        return workflow_status(db, role, data)
    if action == "connect":
        return connect(db, role, agent, entry, data)
    if action == "agents":
        must(role == "a", "only A can list all role profiles")
        return [{"role": row["role"], "agent_id": row["agent_id"], "profile": json.loads(row["profile"]),
                 "last_seen": row["last_seen"], "recent": time.time() - row["last_seen"] < 75,
                 "running_task": row["active_task"] if row["task_state"] == "running" else None,
                 "active_task": row["active_task"], "task_state": row["task_state"]}
                for row in db.execute("""
                    SELECT s.role, s.agent_id, s.profile, s.last_seen, t.id AS active_task,
                           t.state AS task_state
                    FROM agent_sessions AS s
                    LEFT JOIN tasks AS t ON t.worker = s.role AND t.claimed_by = s.agent_id
                        AND t.state IN ('running', 'blocked', 'awaiting-readback', 'awaiting-approval', 'approved')
                    ORDER BY s.role, s.agent_id
                """)]
    if action == "score":
        return score(db, role, data)
    if action == "scores":
        must(role == "a", "only A can list calibration scores")
        scores = [json.loads(row["score"]) for row in db.execute("SELECT score FROM scores")]
        for item in scores:
            item.setdefault("agent_id", LEGACY_AGENT)
        return scores
    if action == "submit":
        return submit(db, roles, role, agent, data)
    if action == "claim":
        return claim(db, roles, role, agent)
    if action == "complete":
        return complete(db, roles, role, agent, data)
    if action == "recover":
        return recover(db, role, agent, data)
    if action == "readback":
        return submit_readback(db, role, agent, data)
    if action == "review-readback":
        return review_readback(db, role, agent, data)
    if action == "retarget":
        return retarget(db, role, agent, data)
    if action == "show":
        return visible(db, role, task_id(data.get("id")))
    if action == "export":
        must(role == "a", "only A can export reports to project files")
        ident = task_id(data.get("id"))
        task = visible(db, role, ident)
        return {
            "task": task,
            "reports": [dict(row) for row in db.execute("""
                SELECT seq, kind, outcome, revision, report, actor_role, actor_agent FROM events
                WHERE task_id = ? AND report IS NOT NULL ORDER BY seq
            """, (ident,))],
        }
    if action == "status":
        return [public(row) for row in db.execute("""
            SELECT * FROM tasks WHERE ? = 'a' OR worker = ? ORDER BY created_at, id
        """, (role, role))]
    if action == "events":
        after = data.get("after", 0)
        must(type(after) is int and 0 <= after < 2**63, "invalid event cursor")
        return [dict(row) for row in db.execute("""
            SELECT e.seq, e.task_id, e.kind, e.created_at, e.outcome, e.revision, t.worker,
                   e.actor_role, e.actor_agent, t.target_agent AS current_target_agent,
                   t.claimed_by AS current_claimed_by
            FROM events AS e JOIN tasks AS t ON t.id = e.task_id
            WHERE e.seq > ? AND (? = 'a' OR t.worker = ?) ORDER BY e.seq LIMIT 100
        """, (after, role, role))]
    raise Rejected("unknown command")


class Hub(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, database, tokens):
        self.database = database
        self.tokens = tokens
        self.changed = threading.Condition()
        with closing(sqlite3.connect(database)) as db, db:
            db.executescript(SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            for table, fields in (("tasks", TASK_FIELDS), ("events", EVENT_FIELDS)):
                columns = {column[1] for column in db.execute(f"PRAGMA table_info({table})")}
                for field, declaration in fields.items():
                    if field not in columns:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {field} {declaration}")
            db.execute("""
                INSERT OR IGNORE INTO agent_sessions(role, agent_id, profile, last_seen)
                SELECT role, ?, profile, last_seen FROM agents
            """, (LEGACY_AGENT,))
            db.execute("""
                UPDATE tasks SET claimed_by = ? WHERE claim_token IS NOT NULL AND claimed_by IS NULL
            """, (LEGACY_AGENT,))
            db.execute("""
                CREATE INDEX IF NOT EXISTS tasks_worker_queue
                ON tasks(worker, state, target_agent, created_at)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS tasks_worker_claimant
                ON tasks(worker, claimed_by, state)
            """)
        super().__init__(("127.0.0.1", port), Handler)

    def authenticate(self, header):
        for role, token in self.tokens.items():
            if hmac.compare_digest(header, token):
                return role
        with closing(sqlite3.connect(self.database)) as db:
            row = db.execute("SELECT name FROM custom_roles WHERE token_digest = ?",
                             (token_digest(header),)).fetchone()
        return row[0] if row else None

    def execute(self, role, agent, key, action, data):
        wait = data.get("wait", 0)
        must(type(wait) is int and 0 <= wait <= 25, "wait must be 0 to 25 seconds")
        if action not in ("claim", "events"):
            wait = 0
        deadline = time.monotonic() + wait
        with self.changed:
            while True:
                with closing(sqlite3.connect(self.database)) as db, db:
                    db.row_factory = sqlite3.Row
                    db.execute("BEGIN IMMEDIATE")
                    entry = session(db, role, agent)
                    if agent != LEGACY_AGENT:
                        if entry:
                            must(hmac.compare_digest(token_digest(key.encode()), entry["token_digest"]),
                                 "invalid agent credential")
                        else:
                            must(action == "connect", "register this agent with connect first")
                            must(not db.execute("SELECT 1 FROM agent_sessions WHERE agent_id = ?",
                                                (agent,)).fetchone(),
                                 "agent ID is already registered in another role")
                    result = dispatch(db, role, agent, entry, action, data)
                    db.execute("UPDATE agent_sessions SET last_seen = ? WHERE role = ? AND agent_id = ?",
                               (time.time(), role, agent))
                if result or wait == 0:
                    if action in ("submit", "workflow", "claim", "complete", "recover", "readback",
                                  "review-readback", "retarget") and result:
                        self.changed.notify_all()
                    return result
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return result
                self.changed.wait(remaining)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(30)
        super().setup()

    def do_POST(self):
        given = self.headers.get("Authorization", "").encode()
        role = self.server.authenticate(given)
        if role is None:
            self.reply(401, {"error": "an authorized role token is required"})
            return
        try:
            agent = self.headers.get("X-AI-Work-Agent")
            if agent is not None:
                must(valid_agent_name(agent), "invalid agent ID")
            length = int(self.headers.get("Content-Length", "0"))
            must(0 < length <= LIMIT, "invalid request size")
            data = json.loads(self.rfile.read(length))
            must(isinstance(data, dict), "expected a JSON object")
            key = self.headers.get("X-AI-Work-Agent-Key", "")
            result = self.server.execute(role, agent or LEGACY_AGENT, key,
                                         self.path.removeprefix("/"), data)
        except (Rejected, ValueError) as error:
            self.reply(400, {"error": str(error)})
        else:
            self.reply(200, {"result": result})

    def reply(self, code, payload):
        body = json.dumps(payload, ensure_ascii=True).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args):
        pass


def token_file(role):
    return RUNTIME / "credentials" / f"{role}.token"


def valid_agent_name(agent):
    return agent != LEGACY_AGENT and re.fullmatch(r"[a-z][a-z0-9_-]{1,63}", agent)


def agent_token_file(agent):
    return RUNTIME / "sessions" / f"{agent}.token"


def write_new_file(path, content):
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(content)
    return True


def initialize(port):
    credentials = RUNTIME / "credentials"
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    credentials.mkdir(mode=0o700, exist_ok=True)
    for role in ROLES:
        write_new_file(token_file(role), secrets.token_urlsafe(32) + "\n")
    write_new_file(RUNTIME / "port", f"{port}\n")
    saved_port = int((RUNTIME / "port").read_text(encoding="utf-8").strip())
    print(json.dumps({"port": saved_port, "address": "127.0.0.1",
                      "credentials": {role: str(token_file(role)) for role in ROLES},
                      "override_port": port if port != saved_port else None}, indent=2))


def serve(port, local_credentials=False):
    tokens = {}
    for role in ROLES:
        token = os.environ.get(f"AI_WORK_TOKEN_{role.upper()}", "")
        if not token and local_credentials and token_file(role).exists():
            token = token_file(role).read_text(encoding="utf-8").strip()
        if token:
            tokens[role] = token
    must(set(tokens) >= {"a", "b", "c"}
         and all(re.fullmatch(r"[A-Za-z0-9_-]{32,}", token) for token in tokens.values())
         and len(set(tokens.values())) == len(tokens), "configure distinct strong tokens for at least A, B and C")
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    database = RUNTIME / "state.sqlite3"
    if not database.exists():
        fd = os.open(database, os.O_CREAT | os.O_WRONLY, 0o600)
        os.close(fd)
    headers = {role: f"Bearer {token}".encode() for role, token in tokens.items()}
    with Hub(port, database, headers) as hub:
        print(f"AI work hub listening on http://127.0.0.1:{port}", flush=True)
        hub.serve_forever()


def call(port, action, data, agent=None, agent_key=""):
    token = os.environ.get("AI_WORK_TOKEN", "")
    must(bool(token), "set AI_WORK_TOKEN for this terminal")
    payload = json.dumps(data).encode()
    must(len(payload) <= LIMIT, "request exceeds the size limit")
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    if agent is not None:
        headers["X-AI-Work-Agent"] = agent
        headers["X-AI-Work-Agent-Key"] = agent_key
    request = Request(f"http://127.0.0.1:{port}/{action}", data=payload, headers=headers)
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=30) as response:
            return json.load(response)["result"]
    except HTTPError as error:
        try:
            detail = json.load(error)["error"]
        except (ValueError, KeyError):
            detail = f"hub returned HTTP {error.code}"
        raise Rejected(detail) from error
    except URLError as error:
        raise Rejected(f"cannot reach local hub: {error.reason}") from error


def read_text(path):
    return sys.stdin.buffer.read().decode("utf-8-sig") if path == "-" else Path(path).read_text(encoding="utf-8-sig")


def save_report(result):
    ident = task_id(result["task"]["id"])
    directory = HERE / "reports"
    directory.mkdir(exist_ok=True)
    path = directory / f"{ident}.md"
    sections = [f"# {ident}\n\n{result['task']['brief'].rstrip()}"]
    for report in result["reports"]:
        parts = [f"Event {report['seq']}", report["outcome"] or report["kind"]]
        if report["actor_agent"]:
            parts.append(f"{report['actor_role']}/{report['actor_agent']}")
        if report["revision"]:
            parts.append(report["revision"])
        sections.append("## " + " · ".join(parts) + "\n\n" + report["report"].rstrip())
    temporary = directory / f".{ident}-{secrets.token_hex(6)}.tmp"
    try:
        temporary.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return str(path)


def run_worker(client, command):
    if command and command[0] == "--":
        command = command[1:]
    must(bool(command), "supply a local adapter after worker --")
    environment = {name: value for name, value in os.environ.items()
                   if name not in ("AI_WORK_TOKEN", "AI_WORK_AGENT_KEY")
                   and not name.startswith("AI_WORK_TOKEN_")}
    while True:
        job = client("claim", {"wait": 25})
        if job is None:
            continue
        token = job.pop(LEASE)
        ident = job["id"]
        print(f"Running adapter for {ident}", file=sys.stderr, flush=True)
        result = subprocess.run(command, input=json.dumps(job), stdout=subprocess.PIPE,
                                text=True, encoding="utf-8", env=environment, cwd=HERE.parent)
        must(result.returncode == 0,
             f"adapter failed for {ident} with exit {result.returncode}. A can recover the task")
        try:
            report = json.loads(result.stdout)
        except ValueError as error:
            raise Rejected(f"adapter returned invalid JSON for {ident}. A can recover the task") from error
        must(isinstance(report, dict), f"adapter report for {ident} must be an object")
        if job["phase"] == "readback":
            client("readback", {"id": ident, LEASE: token, "report": report.get("readback")})
        else:
            payload = {field: report.get(field) for field in ("outcome", "report", "revision")}
            payload.update({"id": ident, LEASE: token})
            client("complete", payload)


def cli():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int)
    parser.add_argument("--token-file", type=Path)
    parser.add_argument("--agent", default=os.environ.get("AI_WORK_AGENT"))
    parser.add_argument("--agent-key-file", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init")
    commands.add_parser("serve").add_argument("--local-credentials", action="store_true")
    commands.add_parser("status")
    commands.add_parser("agents")
    commands.add_parser("roles")
    commands.add_parser("role-info").add_argument("name")
    sub = commands.add_parser("role-create")
    sub.add_argument("name")
    sub.add_argument("--preset", choices=tuple(ROLE_PRESETS), default="specialist")
    sub.add_argument("--title", required=True)
    sub.add_argument("--reason", required=True)
    sub.add_argument("--deliverable", required=True)
    sub.add_argument("--instructions", required=True, help="path to Markdown, or - for stdin")
    commands.add_parser("scores")
    sub = commands.add_parser("connect")
    sub.add_argument("--client", required=True)
    sub.add_argument("--model", required=True)
    sub.add_argument("--tool", dest="tools", action="append")
    sub.add_argument("--skill", dest="skills", action="append")
    sub.add_argument("--mcp", dest="mcps", action="append")
    sub = commands.add_parser("submit")
    sub.add_argument("id")
    sub.add_argument("worker")
    sub.add_argument("brief")
    sub.add_argument("--parent")
    sub.add_argument("--calibration", action="store_true")
    sub.add_argument("--audit-brief")
    sub.add_argument("--for-agent")
    sub.add_argument("--readback", action="store_true")
    sub.add_argument("--skill", dest="skills", action="append")
    sub.add_argument("--mcp", dest="mcps", action="append")
    sub = commands.add_parser("workflow")
    sub.add_argument("id")
    sub.add_argument("plan")
    commands.add_parser("workflow-status").add_argument("id")
    sub = commands.add_parser("score")
    sub.add_argument("id")
    for name in DIMENSIONS:
        sub.add_argument(f"--{name}", type=int, required=True)
    sub.add_argument("--notes", required=True)
    sub = commands.add_parser("claim")
    sub.add_argument("--wait", type=int, default=25)
    sub = commands.add_parser("complete")
    sub.add_argument("id")
    sub.add_argument(LEASE, metavar="claim-token")
    sub.add_argument("outcome", choices=("done", "pass", "fail", "blocked"))
    sub.add_argument("report")
    sub.add_argument("--revision")
    sub = commands.add_parser("readback")
    sub.add_argument("id")
    sub.add_argument(LEASE, metavar="claim-token")
    sub.add_argument("report", help="path to Markdown, or - for stdin")
    sub = commands.add_parser("review-readback")
    sub.add_argument("id")
    sub.add_argument("decision", choices=("approve", "revise"))
    sub.add_argument("--readback-event", type=int, required=True)
    sub.add_argument("--note", required=True)
    sub.add_argument("--brief")
    sub = commands.add_parser("retarget")
    sub.add_argument("id")
    sub.add_argument("--for-agent")
    sub = commands.add_parser("recover")
    sub.add_argument("id")
    sub.add_argument("--confirmed", action="store_true")
    sub.add_argument("--brief")
    commands.add_parser("show").add_argument("id")
    commands.add_parser("export").add_argument("id")
    sub = commands.add_parser("listen")
    sub.add_argument("--after", type=int, default=0)
    sub = commands.add_parser("worker")
    sub.add_argument("command", nargs=argparse.REMAINDER)

    data = vars(parser.parse_args())
    action, port = data.pop("action"), data.pop("port")
    credential = data.pop("token_file")
    agent = data.pop("agent")
    agent_key_file = data.pop("agent_key_file")
    try:
        configured = os.environ.get("AI_WORK_PORT")
        if port is None and configured:
            port = int(configured)
        if port is None:
            port_path = RUNTIME / "port"
            port = int(port_path.read_text(encoding="utf-8").strip()) if port_path.exists() else PORT
        must(1 <= port <= 65535, "port must be between 1 and 65535")
        if credential is not None:
            os.environ["AI_WORK_TOKEN"] = credential.read_text(encoding="utf-8").strip()
        agent_key = os.environ.get("AI_WORK_AGENT_KEY", "").strip()
        if agent is not None:
            must(valid_agent_name(agent), "invalid agent ID")
            if agent_key_file is not None:
                agent_key = agent_key_file.read_text(encoding="utf-8").strip()
            elif not agent_key and agent_token_file(agent).exists():
                agent_key = agent_token_file(agent).read_text(encoding="utf-8").strip()
        else:
            must(agent_key_file is None, "an agent key file requires --agent")

        def client(name, payload):
            return call(port, name, payload, agent, agent_key)

        if action == "init":
            initialize(port)
        elif action == "serve":
            serve(port, local_credentials=data["local_credentials"])
        elif action == "worker":
            run_worker(client, data["command"])
        elif action == "listen":
            cursor = data["after"]
            while True:
                events = client("events", {"after": cursor, "wait": 25})
                for item in events:
                    print(json.dumps(item, ensure_ascii=False), flush=True)
                    cursor = item["seq"]
        else:
            if action == "workflow":
                data["plan"] = load_plan(data["plan"])
            for field in ("brief", "report", "audit_brief", "instructions"):
                if data.get(field) is not None:
                    data[field] = read_text(data[field])
            result = client(action, data)
            if action == "export":
                result = {"path": save_report(result)}
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except KeyboardInterrupt:
        return
    except (Rejected, OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    cli()
