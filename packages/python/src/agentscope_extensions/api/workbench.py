"""WB/1. The browser owns native creation. An intent grants at most one dispatch."""

from __future__ import annotations

import json
import re
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, NoReturn
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from starlette.responses import JSONResponse

from agentscope_extensions.auth.deps import require_governance_manager
from agentscope_extensions.auth.principal import Principal
from agentscope_extensions.config import ModelConfigMissingError
from agentscope_extensions.experts.models import CreateExpertRequest, ExpertStatus
from agentscope_extensions.experts.service import ExpertServiceError

Manager = Annotated[Principal, Depends(require_governance_manager)]
G = "/expert-governance"
INTENTS = G + "/create-intents"
E = "/experts/{expert_id}"


def reject(code: str, status: int = 409) -> NoReturn:
    raise HTTPException(
        status,
        {"error_code": code, "message": code},
        headers={"Cache-Control": "no-store"},
    )


def strict_json(raw):
    def unique(pairs):
        result = dict(pairs)
        if len(pairs) != len(result):
            raise ValueError
        return result

    def invalid(_):
        raise ValueError

    parsed = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    canonical(parsed).encode("utf-8")
    return parsed


def canonical(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


class WBRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def guarded(request: Request):
            try:
                if request.method not in ("GET", "HEAD"):
                    origin = request.headers.get("origin")
                    if (
                        request.headers.get("sec-fetch-site") == "cross-site"
                        or (
                            origin
                            and origin != str(request.base_url).rstrip("/")
                            and origin not in request.app.state.settings.cors_origins
                        )
                        or (
                            "cookie" in request.headers
                            and not origin
                            and request.headers.get("sec-fetch-site") != "same-origin"
                        )
                    ):
                        reject("UNTRUSTED_ORIGIN", 403)
                    if (
                        request.headers.get("content-type", "").split(";")[0].lower()
                        != "application/json"
                    ):
                        reject("JSON_REQUIRED", 415)
                    raw = bytearray()
                    async for chunk in request.stream():
                        if len(raw) + len(chunk) > 1048576:
                            reject("BODY_TOO_LARGE", 413)
                        raw.extend(chunk)
                    try:
                        request._json = strict_json(raw.decode("utf-8"))
                        request._body = bytes(raw)
                    except (ValueError, RecursionError):
                        reject("INVALID_JSON", 422)
                response = await handler(request)
            except (RequestValidationError, RecursionError) as err:
                location = []
                if isinstance(err, RequestValidationError) and err.errors():
                    location = [
                        k
                        for k in err.errors()[0].get("loc", ())
                        if isinstance(k, int)
                        or str(k)
                        in {
                            "name",
                            "description",
                            "category_id",
                            "folder_id",
                            "tag_ids",
                            "native",
                            "system_prompt",
                            "chat_config",
                            "context_config",
                            "invite_config",
                            "react_config",
                            "business",
                            "items",
                            "config",
                            "tools",
                            "edit_version",
                            "source_token",
                            "schema_version",
                        }
                    ]
                response = JSONResponse(
                    {
                        "detail": {
                            "error_code": "INVALID_INPUT",
                            "message": "INVALID_INPUT",
                            "field": "/" + "/".join(map(str, location)),
                        }
                    },
                    422,
                )
            except ExpertServiceError as exc:
                response = JSONResponse({"detail": exc.to_detail()}, exc.status_code)
            except HTTPException as exc:
                response = JSONResponse(
                    {"detail": exc.detail}, exc.status_code, headers=exc.headers
                )
            response.headers["Cache-Control"] = "no-store"
            return response

        return guarded


router = APIRouter(prefix="/api/v1", tags=["workbench"], route_class=WBRoute)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


Ref = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^\S+$")]
Hash = Annotated[str, Field(pattern="^[a-f0-9]{64}$")]


SECRET = re.compile(
    r"(?i)(?:bearer\s+[\w.\-]+|"
    r"(?:api[_-]?key|password|token|authorization|secret)[\"']?\s*[:=]\s*\S+|"
    r"://[^\s/]+@|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bsk-[a-zA-Z0-9_-]{16,})"
)


class Meta(Strict):
    name: str
    description: str = Field(default="", max_length=4096)
    category_id: Ref | None = None
    folder_id: Ref | None = None
    tag_ids: list[Ref] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def no_credentials(self):
        if SECRET.search(canonical(self.model_dump())):
            raise ValueError
        return self

    @field_validator("name")
    @classmethod
    def valid_name(cls, value):
        name = value.strip()
        if not name or len(name.encode("utf-16-le")) > 256:
            raise ValueError
        return name

    @field_validator("description")
    @classmethod
    def trim(cls, value):
        return value.strip()

    @field_validator("tag_ids")
    @classmethod
    def dedup(cls, values):
        return list(dict.fromkeys(values))


def as_uuid(value):
    try:
        if str(UUID(value)) == value:
            return value
    except (TypeError, ValueError, AttributeError):
        pass
    reject("INVALID_UUID", 422)


class Claim(Strict):
    intent_hash: Hash


class Prepare(Claim):
    op: str
    meta: Meta


class Binding(Strict):
    op: str | None = None
    agent_id: Ref
    meta: Meta


class Result(Strict):
    agent_id: Ref | None = None
    rejected_422: bool = False

    @model_validator(mode="after")
    def one(self):
        if self.model_fields_set not in ({"agent_id"}, {"rejected_422"}) or not (
            self.agent_id or self.rejected_422
        ):
            raise ValueError
        return self


def now():
    return datetime.now(UTC).isoformat()


@contextmanager
def tx(state):
    guard = state.db_guard
    with guard.lock:
        try:
            yield guard.conn
            guard.conn.commit()
        except Exception:
            guard.conn.rollback()
            raise


def event(db, p, action, target):
    db.execute(
        "INSERT INTO workbench_event(event_id,subject,action,target,created_at) "
        "VALUES(?,?,?,?,?)",
        (str(uuid4()), p.subject, action, target, now()),
    )


def mapped(state, p):
    user, _ = state.governance_service.native_user(p)
    if not user:
        reject("NATIVE_IDENTITY_UNMAPPED")
    return user


def taxonomy(state, meta):
    state.expert_service._validate_taxonomy_refs(
        category_id=meta.category_id, folder_id=meta.folder_id, tag_ids=meta.tag_ids
    )
    if (
        meta.folder_id
        and state.expert_store.get_folder(meta.folder_id).category_id
        != meta.category_id
    ):
        reject("FOLDER_CATEGORY_MISMATCH", 422)


def lookup(db, p, op):
    row = db.execute(
        "SELECT * FROM workbench_intent WHERE subject=? AND op=?",
        (p.subject, as_uuid(op)),
    ).fetchone()
    if not row:
        reject("INTENT_NOT_FOUND", 404)
    return dict(row)


def public(row):
    data = {k: v for k, v in dict(row).items() if k not in ("subject", "intent_hash")}
    data.update(
        meta=json.loads(row["meta"]),
        closed=bool(row["closed"]),
        can_dispatch=not row["closed"] and row["phase"] == "PREPARED",
    )
    return data


@router.get(INTENTS)
def pending(request: Request, p: Manager):
    with tx(request.app.state) as db:
        return [
            public(r)
            for r in db.execute(
                "SELECT * FROM workbench_intent WHERE subject=? AND closed=0 AND "
                "phase IN ('PREPARED','DISPATCHED','IDENTIFIED') ORDER BY "
                "created_at,op",
                (p.subject,),
            ).fetchall()
        ]


@router.get(INTENTS + "/{op}")
def read_one(request: Request, p: Manager, op: str):
    with tx(request.app.state) as db:
        return public(lookup(db, p, op))


@router.post(INTENTS)
def prepare(request: Request, response: Response, p: Manager, body: Prepare):
    state = request.app.state
    mapped(state, p)
    stamp = now()
    meta = canonical(body.meta.model_dump())
    with tx(state) as db:
        taxonomy(state, body.meta)
        added = db.execute(
            "INSERT INTO "
            "workbench_intent(subject,op,meta,intent_hash,phase,created_at,updated_at) "
            "VALUES(?,?,?,?,'PREPARED',?,?) ON CONFLICT(subject,op) DO NOTHING",
            (p.subject, as_uuid(body.op), meta, body.intent_hash, stamp, stamp),
        ).rowcount
        row = lookup(db, p, body.op)
        if row["meta"] != meta or row["intent_hash"] != body.intent_hash:
            reject("INTENT_CONFLICT")
        if added:
            event(db, p, "prepare", body.op)
            response.status_code = 201
        return public(row)


@router.post(INTENTS + "/{op}/claim")
def claim(request: Request, p: Manager, op: str, body: Claim):
    state = request.app.state
    mapped(state, p)
    with tx(state) as db:
        row = lookup(db, p, op)
        if row["intent_hash"] != body.intent_hash:
            reject("INTENT_CONFLICT")
        taxonomy(state, Meta.model_validate(json.loads(row["meta"])))
        won = (
            db.execute(
                "UPDATE workbench_intent SET phase='DISPATCHED',updated_at=? "
                "WHERE subject=? AND op=? AND phase='PREPARED' AND closed=0 AND "
                "intent_hash=?",
                (now(), p.subject, op, body.intent_hash),
            ).rowcount
            == 1
        )
        if won:
            event(db, p, "dispatch", op)
        return {"dispatch": won, "phase": lookup(db, p, op)["phase"]}


@router.post(INTENTS + "/{op}/result")
def result(request: Request, p: Manager, op: str, body: Result):
    phase = "IDENTIFIED" if body.agent_id else "REJECTED"
    with tx(request.app.state) as db:
        changed = db.execute(
            "UPDATE workbench_intent SET phase=?,agent_id=?,updated_at=? WHERE "
            "subject=? AND op=? AND phase='DISPATCHED'",
            (phase, body.agent_id, now(), p.subject, as_uuid(op)),
        ).rowcount
        row = lookup(db, p, op)
        if row["phase"] not in (phase, "BOUND") or row["agent_id"] != body.agent_id:
            reject("INTENT_CONFLICT")
        if changed:
            event(db, p, phase, op)
        return public(row)


@router.post(INTENTS + "/{op}/close")
def close(request: Request, p: Manager, op: str, body: Strict):
    with tx(request.app.state) as db:
        if db.execute(
            "UPDATE workbench_intent SET closed=1,updated_at=? WHERE subject=? "
            "AND op=? AND closed=0",
            (now(), p.subject, as_uuid(op)),
        ).rowcount:
            event(db, p, "close", op)
        return public(lookup(db, p, op))


@router.post(G + "/bindings")
def bind(request: Request, response: Response, p: Manager, body: Binding):
    state = request.app.state
    mapped(state, p)
    with tx(state) as db:
        taxonomy(state, body.meta)
        if body.op is not None:
            row = lookup(db, p, body.op)
            if (
                row["phase"] not in ("IDENTIFIED", "BOUND")
                or row["agent_id"] != body.agent_id
                or row["meta"] != canonical(body.meta.model_dump())
                or row["closed"]
                and row["phase"] != "BOUND"
            ):
                reject("INTENT_CONFLICT")
            if row["phase"] == "BOUND":
                return state.expert_service.get_expert(p, row["expert_id"])
    # The existing service owns its transaction. A lost response is recoverable
    # by replaying the same binding, never by creating another native agent.
    expert, created = state.expert_service.create_expert(
        p,
        CreateExpertRequest(
            **body.meta.model_dump(),
            mode="bind_existing",
            agent_id=body.agent_id,
            status=ExpertStatus.DRAFT,
        ),
    )
    if body.op:
        with tx(state) as db:
            if db.execute(
                "UPDATE workbench_intent SET "
                "phase='BOUND',expert_id=?,updated_at=? WHERE subject=? AND op=? "
                "AND phase='IDENTIFIED' AND agent_id=?",
                (expert.expert_id, now(), p.subject, body.op, body.agent_id),
            ).rowcount:
                event(db, p, "bound", body.op)
            if lookup(db, p, body.op)["expert_id"] != expert.expert_id:
                reject("INTENT_CONFLICT")
    response.status_code = 201 if created else 200
    return expert


def scope(state, p, expert_id):
    expert = state.expert_store.get_expert(expert_id)
    if not expert or not state.governance_service.in_scope(p, expert):
        reject("EXPERT_NOT_FOUND", 404)
    return expert


def model_summary(state, expert_id):
    settings = state.settings
    result = {
        "state": "missing",
        "origin": "none",
        "label": "未配置",
        "fallback_configured": False,
    }
    try:
        primary, fallback = settings.resolve_chat_model_configs(expert_id)
        if not all(
            isinstance(primary.get(k), str) and primary[k].strip()
            for k in ("type", "credential_id", "model")
        ):
            raise ValueError
        override = expert_id in json.loads(settings.expert_chat_model_configs or "{}")
        result.update(
            state="configured",
            origin="expert" if override else "default",
            label="专家模型" if override else "平台默认模型",
            fallback_configured=bool(fallback),
        )
    except ModelConfigMissingError:
        pass
    except ValueError:
        result.update(state="invalid", label="配置无效")
    return result


def view(state, p, expert_id):
    expert = scope(state, p, expert_id)
    health, reason = state.governance_service.binding_health(p, expert.agent_id)
    ok = health.value == "HEALTHY"
    manages = p.can_manage_experts()
    archived = expert.deleted_at is not None or expert.status == ExpertStatus.ARCHIVED
    native_status, agents = state.governance_service.native_list(p)
    record = agents.get(expert.agent_id) if native_status.complete else None
    capabilities = {
        "can_edit_native": bool(record and record.get("editable"))
        and manages
        and not archived,
        "can_edit_metadata": manages and not archived,
        "can_debug": manages and ok and not archived,
        "can_archive": manages and not archived,
        "can_view_authorizations": manages and not archived,
        "can_view_subscriptions": manages and not archived,
        "can_view_resources": manages and not archived,
    }
    native = None
    if record:
        native = {
            "agent_id": record["id"],
            "name": record.get("name"),
            "source": record.get("source"),
            "user_id": record.get("user_id"),
            "editable": record.get("editable"),
        }
    debug_reason = None if capabilities["can_debug"] else (reason or "DEBUG_DENIED")
    return {
        "expert": expert,
        "model": model_summary(state, expert_id),
        "health": health,
        "owners": {
            "governance": expert.owner_id,
            "native": expert.native_owner_id,
        },
        "capabilities": capabilities,
        "native": native,
        "actions": {
            "read": {"allowed": True, "reason_code": None},
            "edit": {"allowed": ok and not archived, "reason_code": reason},
            "preflight": {"allowed": False, "reason_code": "DRAFT_REQUIRED"},
            "debug_source": {
                "allowed": capabilities["can_debug"],
                "reason_code": debug_reason,
            },
        },
        "service": {"state": "UNVERIFIED"},
    }
