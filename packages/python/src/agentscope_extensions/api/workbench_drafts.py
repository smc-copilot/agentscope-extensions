"""One shared workbench head per expert. No mutation of active plans or native data."""

from __future__ import annotations

import json
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import ValidationError

from agentscope_extensions.adapters.agentscope.client import AgentScopeError
from agentscope_extensions.api.workbench import (
    E,
    G,
    Manager,
    WBRoute,
    as_uuid,
    canonical,
    event,
    mapped,
    model_summary,
    now,
    reject,
    scope,
    taxonomy,
    tx,
    view,
)
from agentscope_extensions.api.workbench_resources import (
    MAX,
    Body,
    Business,
    Diff,
    Kind,
    Version,
    Write,
    catalog,
    digest,
    issue_list,
    projection,
    validate_selection,
)

router = APIRouter(prefix="/api/v1", tags=["workbench"], route_class=WBRoute)


@router.get(G + "/workbench/catalog")
@router.get(E + "/workbench/catalog")
def choices(
    request: Request, p: Manager, kind: Kind, expert_id: str | None = None, q: str = ""
):
    state = request.app.state
    mapped(state, p)
    if expert_id is not None:
        scope(state, p, expert_id)
    entries, status = catalog(state, p)
    public = projection(entries)
    needle = q.strip().casefold()
    return dict(
        entries=[
            e
            for e in public
            if e["kind"] == kind
            and needle in (e["name"] + " " + e["resource_ref"]).casefold()
        ],
        source_state=status,
        catalog_token=digest(public),
        next_cursor=None,
    )


@router.get(G + "/workbench/defaults")
def defaults(request: Request, p: Manager):
    state = request.app.state
    mapped(state, p)
    return {"model": model_summary(state, ""), "owner": p.subject}


def native_read(state, p, expert):
    user = mapped(state, p)
    try:
        records = state.agentscope_client.list_agents(user, require_complete=True)
        if any(not isinstance(r, dict) or not r.get("id") for r in records):
            reject("SOURCE_UNVERIFIED", 503)
        rows = [r for r in records if r["id"] == expert.agent_id]
        if not rows:
            reject("SOURCE_NOT_VISIBLE")
        if len(rows) != 1:
            reject("SOURCE_UNVERIFIED", 503)
        rec = rows[0]
        if rec.get("user_id") != user or rec.get("editable") is not True:
            reject("NATIVE_READ_ONLY", 403)
        data = rec["data"]
        if not isinstance(data.get("name"), str) or not isinstance(
            data.get("system_prompt"), str
        ):
            reject("SOURCE_UNVERIFIED", 503)
        chat = dict(data.get("chat_config", {}))
        # The native v2 editor excludes the internal summary schema.
        context = dict(chat.get("context_config", {}))
        context.pop("summary_schema", None)
        chat["context_config"] = context
        return {
            "system_prompt": data["system_prompt"],
            "chat_config": {
                k: chat.get(k, {})
                for k in ("context_config", "react_config", "invite_config")
            },
        }
    except (AgentScopeError, ValueError, KeyError, AttributeError, TypeError):
        reject("SOURCE_UNVERIFIED", 503)


def source(state, expert, native):
    plan = state.resource_store.get_active_plan(expert.expert_id)
    items = []
    if plan:
        if plan.get("runtime_profile_id"):
            reject("PROTECTED_SOURCE")
        items = [
            i.model_dump(mode="json")
            for i in state.resource_store.list_items(plan["plan_id"])
        ]
    seed = {
        k: getattr(expert, k)
        for k in ("name", "description", "category_id", "folder_id", "tag_ids")
    }
    seed.update(
        native=native,
        business={k: "" for k in Business.model_fields},
        items=items,
        runtime_profile=None,
    )
    try:
        seed = Body.model_validate(seed).model_dump(exclude_unset=True)
    except ValidationError:
        reject("PROTECTED_SOURCE")
    token = digest(
        {
            "expert_id": expert.expert_id,
            "agent_id": expert.agent_id,
            "owner": expert.owner_id,
            "status": expert.status,
            "revision": plan["revision"] if plan else None,
            "plan_id": plan["plan_id"] if plan else None,
            "source": seed,
        }
    )
    return seed, token


def read_head(db, expert_id):
    row = db.execute(
        "SELECT * FROM expert_draft WHERE expert_id=?", (expert_id,)
    ).fetchone()
    return dict(row) if row else None


def version(row):
    return row["edit_version"] if row else 0


def changed(left, right, path=""):
    if isinstance(left, dict) and isinstance(right, dict):
        return [
            v
            for k in sorted(set(left) | set(right))
            for v in changed(left.get(k), right.get(k), path + "/" + k)
        ]
    return [] if canonical(left) == canonical(right) else [path]


@router.get(E + "/workbench")
def workbench(request: Request, p: Manager, expert_id: str):
    state = request.app.state
    out = view(state, p, expert_id)
    expert = out["expert"]
    try:
        if out["health"].value != "HEALTHY":
            reject(
                "SOURCE_NOT_VISIBLE"
                if out["health"].value == "UNHEALTHY"
                else "SOURCE_UNVERIFIED"
            )
        native = native_read(state, p, expert)
        with tx(state) as db:
            seed, token = source(state, scope(state, p, expert_id), native)
            row = read_head(db, expert_id)
            out.update(
                source_token=token,
                source=seed,
                legacy_warning=bool(state.resource_store.get_draft_plan(expert_id)),
                draft=dict(
                    schema_version=1,
                    edit_version=version(row),
                    source_token=row["source_token"] if row else token,
                    body=json.loads(row["body"]) if row else seed,
                ),
            )
            if row:
                out.update(
                    saved_at=row["saved_at"],
                    editor=row["editor"],
                    content_digest=row["content_digest"],
                    base_source=json.loads(row["source_snapshot"]),
                )
                drift = token != row["source_token"]
                out["actions"]["preflight"] = {
                    "allowed": not drift,
                    "reason_code": "SOURCE_CHANGED" if drift else None,
                }
    except HTTPException as exc:
        if exc.status_code == 404:
            raise
        out["actions"]["edit"] = {
            "allowed": False,
            "reason_code": exc.detail["error_code"],
        }
    return out


def lock_and_check(state, db, p, expert_id, original):
    if isinstance(db, sqlite3.Connection):
        db.execute("BEGIN IMMEDIATE")
    else:
        db.execute(
            "SELECT expert_id FROM experts WHERE expert_id=? FOR UPDATE", (expert_id,)
        ).fetchone()
    expert = scope(state, p, expert_id)
    if expert.agent_id != original.agent_id:
        reject("SOURCE_CHANGED")
    return expert


@router.put(E + "/draft")
def save(
    request: Request,
    p: Manager,
    expert_id: str,
    body: Write,
    key: Annotated[str, Header(alias="Idempotency-Key")],
):
    state = request.app.state
    args = (p.subject, expert_id, "save", as_uuid(key))
    fingerprint = digest(body.model_dump(exclude_unset=True))
    original = scope(state, p, expert_id)
    native = native_read(state, p, original)
    entries, _ = catalog(state, p)
    with tx(state) as db:
        expert = lock_and_check(state, db, p, expert_id, original)
        receipt = db.execute(
            "SELECT * FROM draft_receipt WHERE subject=? AND expert_id=? AND "
            "action=? AND request_key=?",
            args,
        ).fetchone()
        if receipt:
            if receipt["fingerprint"] != fingerprint:
                reject("IDEMPOTENCY_MISMATCH")
            return {**json.loads(receipt["receipt"]), "replayed": True}
        seed, token = source(state, expert, native)
        row = read_head(db, expert_id)
        if body.edit_version != version(row):
            reject("EDIT_CONFLICT")
        old_token = row["source_token"] if row else token
        if body.source_token != token or body.rebase_from != (
            old_token if old_token != token else None
        ):
            reject("SOURCE_CHANGED")
        if version(row) == MAX:
            reject("VERSION_EXHAUSTED")
        taxonomy(state, body.body)
        old = json.loads(row["body"]) if row else seed
        validate_selection(body.body, old, entries)
        content = body.body.model_dump(exclude_unset=True)
        saved = now()
        content_hash = digest(content)
        values = (
            expert_id,
            version(row) + 1,
            token,
            canonical(seed),
            canonical(content),
            content_hash,
            p.subject,
            saved,
        )
        if row:
            if (
                db.execute(
                    "UPDATE expert_draft SET "
                    "edit_version=?,source_token=?,source_snapshot=?,body=?,"
                    "content_digest=?,editor=?,saved_at=? "
                    "WHERE expert_id=? AND edit_version=?",
                    (*values[1:], expert_id, body.edit_version),
                ).rowcount
                != 1
            ):
                reject("EDIT_CONFLICT")
        else:
            db.execute(
                "INSERT INTO "
                "expert_draft(expert_id,edit_version,source_token,"
                "source_snapshot,body,content_digest,editor,saved_at) "
                "VALUES(?,?,?,?,?,?,?,?)",
                values,
            )
        response = dict(
            expert_id=expert_id,
            edit_version=values[1],
            content_digest=content_hash,
            source_token=token,
            saved_at=saved,
            replayed=False,
            invalidated=["preflight"],
        )
        db.execute(
            "INSERT INTO "
            "draft_receipt(subject,expert_id,action,request_key,fingerprint,receipt) "
            "VALUES(?,?,?,?,?,?)",
            (*args, fingerprint, canonical(response)),
        )
        event(db, p, "draft.save", expert_id)
        return response


@router.post(E + "/draft/diff")
def diff(request: Request, p: Manager, expert_id: str, body: Diff):
    state = request.app.state
    expert = scope(state, p, expert_id)
    native = native_read(state, p, expert)
    with tx(state) as db:
        seed, token = source(state, scope(state, p, expert_id), native)
        row = read_head(db, expert_id)
        current = json.loads(row["body"]) if row else seed
        base = json.loads(row["source_snapshot"]) if row else seed
        local = (
            body.working_copy.model_dump(exclude_unset=True)
            if body.working_copy
            else current
        )
        return dict(
            edit_version=version(row),
            source_token=token,
            source_changed=token != body.source_token,
            edit_conflict=body.edit_version != version(row),
            source_changes=changed(base, seed),
            head_changes=changed(base, current),
            local_changes=changed(current, local),
        )


@router.post(E + "/draft/preflight")
def preflight(request: Request, p: Manager, expert_id: str, body: Version):
    state = request.app.state
    expert = scope(state, p, expert_id)
    native = native_read(state, p, expert)
    entries, _ = catalog(state, p)
    with tx(state) as db:
        _, token = source(state, scope(state, p, expert_id), native)
        row = read_head(db, expert_id)
        if not row:
            reject("DRAFT_REQUIRED")
        if version(row) != body.edit_version:
            reject("EDIT_CONFLICT")
        if token != row["source_token"] or token != body.source_token:
            reject("SOURCE_CHANGED")
        model = model_summary(state, expert_id)
        issues = issue_list(Body.model_validate_json(row["body"]), model, entries)
        return dict(
            expert_id=expert_id,
            edit_version=version(row),
            source_token=token,
            content_digest=row["content_digest"],
            catalog_token=digest(projection(entries)),
            policy_token=digest({"model": model, "policy": "WB/1"}),
            checked_at=now(),
            status="BLOCKED"
            if any(i["severity"] == "BLOCKER" for i in issues)
            else "UNVERIFIED",
            execution="NOT_TESTED",
            issues=issues,
        )
