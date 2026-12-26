"""Strict, metadata-only catalog and write projection. No connector calls."""

from __future__ import annotations

import re
from hashlib import sha256
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter, ValidationError, model_validator

from agentscope_extensions.api.workbench import (
    SECRET,
    Hash,
    Meta,
    Strict,
    canonical,
    reject,
    strict_json,
)

MAX = 9007199254740991
Counter = Annotated[int, Field(ge=0, le=MAX)]
Text = Annotated[str, Field(max_length=4096)]
Short = Annotated[str, Field(max_length=256)]
Id = Annotated[str, Field(min_length=1, max_length=256, pattern=r"^[\w@.:/-]+$")]
Kind = Literal["SKILL", "READONLY_ASSET", "MCP", "KNOWLEDGE", "RUNTIME"]


def digest(data):
    return sha256(canonical(data).encode()).hexdigest()


def safe(data):
    if SECRET.search(canonical(data)):
        raise ValueError("credential-like input")
    return data


class Business(Strict):
    audience: Text
    task: Text
    input: Text
    deliverable: Text
    limits: Text
    scenario_ref: Short
    case_ref: Short
    reviewer_ref: Short


class Context(Strict):
    trigger_ratio: float = Field(default=0.8, gt=0, le=0.9)
    reserve_ratio: float = Field(default=0.1, gt=0, lt=0.9)
    context_buffer_ratio: float = Field(default=0.2, ge=0, le=1)
    tool_result_limit: int = Field(default=50000, ge=0, le=MAX)
    compression_fallback_to_truncation: bool = True
    compression_tool_enabled: bool = False
    max_image_num: Counter = 5
    compression_prompt: str = Field(default="", max_length=65536)
    summary_template: str = Field(default="", max_length=65536)

    @model_validator(mode="after")
    def ratios(self):
        if max(self.reserve_ratio, self.context_buffer_ratio) >= self.trigger_ratio:
            raise ValueError
        return self


class ReAct(Strict):
    max_iters: Counter = 50
    structured_output_grace_iters: int = Field(default=5, ge=1, le=MAX)
    interruption_message: Text = ""
    interruption_raise_cancelled_error: bool = False
    stop_on_reject: bool = False


class Invite(Strict):
    invitable: bool = False
    invite_description: Text | None = None

    @model_validator(mode="after")
    def description_required(self):
        if self.invitable and not (self.invite_description or "").strip():
            raise ValueError
        return self


class Chat(Strict):
    context_config: Context
    react_config: ReAct
    invite_config: Invite


class Native(Strict):
    system_prompt: str = Field(max_length=65536)
    chat_config: Chat


class Selection(Strict):
    kind: Kind
    resource_ref: Id
    source: Id
    version: Id
    digest: Hash | Literal[""]

    def key(self):
        return (self.kind, self.resource_ref, self.source, self.version, self.digest)

    @model_validator(mode="after")
    def refs(self):
        if any(".." in v or "://" in v or v.startswith("/") for v in self.key()):
            raise ValueError
        return self


class Profile(Strict):
    image_digest: str
    dependency_lock_ref: str
    mount_policy_ref: str
    egress_policy_ref: str


class Entry(Selection):
    runtime_profile: Profile | None = None
    name: Annotated[str, Field(min_length=1, max_length=128)]
    subjects: list[Short] = Field(min_length=1)
    tools: list[Id] = Field(default_factory=list, max_length=200)
    allow_full: bool = False
    description: Text = ""
    dependencies: list[Id] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def policy(self):
        if self.kind != "RUNTIME" and self.runtime_profile is not None:
            raise ValueError("only registered environments can declare a profile")
        if (self.kind == "MCP") != bool(self.tools) or len(self.tools) != len(
            set(self.tools)
        ):
            raise ValueError
        if self.kind != "KNOWLEDGE" and self.allow_full:
            raise ValueError
        if any(not re.fullmatch(r"[\w.-]+", t) for t in self.tools):
            raise ValueError
        return self


class Knowledge(Strict):
    access: Literal["read"]
    identity_mode: Literal["employee"]
    purpose: Text
    scope: Literal["passages", "full"] = "passages"


class Tools(Strict):
    identity_mode: Literal["employee"]
    tools: list[Id] = Field(min_length=1, max_length=200)


class ReadOnlyAsset(Strict):
    read_only: Literal[True]


class Item(Selection):
    item_id: Id
    required: bool
    depends_on: list[Id] = Field(max_length=200)
    sort_order: Counter
    config: Strict | Knowledge | Tools | ReadOnlyAsset

    @model_validator(mode="after")
    def kind_config(self):
        expected = {
            "SKILL": Strict,
            "KNOWLEDGE": Knowledge,
            "MCP": Tools,
            "READONLY_ASSET": ReadOnlyAsset,
            "RUNTIME": Strict,
        }[self.kind]
        if type(self.config) is not expected:
            raise ValueError
        if isinstance(self.config, Tools) and len(set(self.config.tools)) != len(
            self.config.tools
        ):
            raise ValueError
        return self


class Body(Meta):
    description: Text
    category_id: Id | None
    folder_id: Id | None
    tag_ids: list[Id] = Field(max_length=200)
    business: Business
    native: Native
    items: list[Item] = Field(max_length=200)
    runtime_profile: Profile | None

    @model_validator(mode="after")
    def graph(self):
        safe(self.model_dump())
        graph = {i.item_id: i.depends_on for i in self.items}
        if len(graph) != len(self.items) or len({i.key() for i in self.items}) != len(
            self.items
        ):
            raise ValueError
        done = set()
        while graph:
            ready = {
                k
                for k, deps in graph.items()
                if set(deps) <= done and len(deps) == len(set(deps))
            }
            if not ready:
                raise ValueError
            for k in ready:
                del graph[k]
            done.update(ready)
        return self


class Version(Strict):
    edit_version: Counter
    source_token: Hash


class Write(Version):
    schema_version: int = Field(ge=1, le=1)
    body: Body
    rebase_from: Hash | None = None

    @model_validator(mode="after")
    def rebase(self):
        if "rebase_from" in self.model_fields_set and self.rebase_from is None:
            raise ValueError
        return self


class Diff(Version):
    working_copy: Body | None = None


def catalog(state, p):
    file = state.settings.workbench_catalog_path
    if not file:
        return {}, "UNCONFIGURED"
    try:
        if file.stat().st_size > 4194304:
            raise ValueError
        raw = strict_json(file.read_text(encoding="utf-8"))
        records = TypeAdapter(list[Entry]).validate_python(safe(raw))
        if len({r.key() for r in records}) != len(records):
            raise ValueError
        return {r.key(): r for r in records if p.subject in r.subjects}, "OK"
    except (OSError, RecursionError, ValueError, ValidationError):
        return {}, "UNVERIFIED"


def projection(entries):
    return [
        e.model_dump(exclude={"subjects"}, exclude_none=True)
        for _, e in sorted(entries.items())
    ]


def registered_profile(entry: Entry) -> Profile:
    # Preserve incomplete catalog records as visibly unverified drafts.
    return entry.runtime_profile or Profile(
        image_digest="",
        dependency_lock_ref="",
        mount_policy_ref="",
        egress_policy_ref="",
    )


def valid_runtime_pair(body):
    count = sum(item.kind == "RUNTIME" for item in body.items)
    return count <= 1 and bool(count) == (body.runtime_profile is not None)


def validate_selection(body, old, entries):
    # Existing drafts must remain readable so their owners can repair them.
    if not valid_runtime_pair(body):
        reject("RUNTIME_PROFILE_MISMATCH", 422)
    previous = {i["item_id"]: i for i in old["items"]}
    for item in body.items:
        before = previous.get(item.item_id)
        unchanged = before == item.model_dump(exclude_unset=True)
        if item.kind == "RUNTIME":
            entry = entries.get(item.key())
            if entry is None:
                if (
                    not unchanged
                    or body.runtime_profile.model_dump() != old["runtime_profile"]
                ):
                    reject("RESOURCE_UNAVAILABLE", 422)
            elif body.runtime_profile != registered_profile(entry):
                reject("RUNTIME_PROFILE_MISMATCH", 422)
        if unchanged:
            continue
        if before is None:
            try:
                if str(UUID(item.item_id)) != item.item_id:
                    raise ValueError
            except ValueError:
                reject("INVALID_ITEM_ID", 422)
        elif Item.model_validate(before).key() != item.key():
            reject("REPLACE_WITH_NEW_ITEM_ID", 422)
        entry = entries.get(item.key())
        if not entry:
            reject("RESOURCE_UNAVAILABLE", 422)
        if isinstance(item.config, Tools) and not set(item.config.tools) <= set(
            entry.tools
        ):
            reject("TOOL_NOT_ALLOWED", 422)
        if (
            isinstance(item.config, Knowledge)
            and item.config.scope == "full"
            and not entry.allow_full
        ):
            reject("KNOWLEDGE_SCOPE_DENIED", 422)


def issue_list(body, model, entries):
    findings = []

    def add(
        code, path, impact, action, item=None, role="业务负责人", severity="BLOCKER"
    ):
        findings.append(
            dict(
                code=code,
                severity=severity,
                path=path,
                item_id=item.item_id if item else None,
                impact=impact,
                owner_role=role,
                next_action=action,
            )
        )

    for key in (
        "audience",
        "task",
        "input",
        "deliverable",
        "limits",
        "scenario_ref",
        "case_ref",
        "reviewer_ref",
    ):
        if not getattr(body.business, key).strip():
            add("FIELD_REQUIRED", "/business/" + key, "业务信息不完整", "补充该字段")
    if model["state"] != "configured":
        add(
            "MODEL_UNAVAILABLE",
            "/model",
            "无法确认可用模型",
            "核对模型配置",
            role="平台管理员",
        )
    if not valid_runtime_pair(body):
        add(
            "RUNTIME_PROFILE_MISMATCH",
            "/runtime_profile",
            "运行环境数量或配置不一致",
            "清除多余配置或重新选择一个登记环境",
            role="环境管理员",
        )
    refs = {i.resource_ref for i in body.items}
    for item in body.items:
        base = "/items/" + item.item_id
        entry = entries.get(item.key())
        level = "BLOCKER" if item.required else "WARNING"
        if not entry:
            add(
                "CATALOG_UNVERIFIED",
                base,
                "目录缺少可核对条目",
                "检查版本和可见范围",
                item,
                "资源管理员",
                level,
            )
        elif any(r not in refs for r in entry.dependencies):
            add(
                "DEPENDENCY_UNAVAILABLE",
                base,
                "资源依赖缺失",
                "补齐依赖",
                item,
                "资源管理员",
                level,
            )
        if item.kind == "SKILL":
            add(
                "PACKAGE_UNVERIFIED" if item.digest else "MISSING_PACKAGE",
                base,
                "未核对登记包",
                "复核制品和摘要",
                item,
                "资源管理员",
                level,
            )
        elif item.kind == "RUNTIME":
            profile = body.runtime_profile
            if entry and profile != registered_profile(entry):
                add(
                    "RUNTIME_PROFILE_MISMATCH",
                    "/runtime_profile",
                    "运行环境登记配置已变化",
                    "重新选择登记环境并核对配置",
                    item,
                    "环境管理员",
                    "BLOCKER",
                )
            missing = profile is None or not all(
                (
                    profile.image_digest,
                    profile.dependency_lock_ref,
                    profile.mount_policy_ref,
                    profile.egress_policy_ref,
                )
            )
            if missing:
                add(
                    "RUNTIME_LOCK_MISSING",
                    "/runtime_profile",
                    "运行环境锁或策略缺失",
                    "补齐镜像摘要、依赖锁、挂载和出口策略",
                    item,
                    "环境管理员",
                    level,
                )
        elif (
            item.kind == "MCP"
            and entry
            and not set(item.config.tools) <= set(entry.tools)
        ):
            add(
                "TOOL_NOT_ALLOWED",
                base,
                "工具已不在批准清单",
                "重新选择工具",
                item,
                "资源管理员",
            )
        elif (
            item.kind == "KNOWLEDGE"
            and entry
            and item.config.scope == "full"
            and not entry.allow_full
        ):
            add(
                "KNOWLEDGE_SCOPE_DENIED",
                base,
                "全文读取范围已变化",
                "改为检索片段",
                item,
                "资源管理员",
            )
        if item.kind != "SKILL":
            add(
                "ACCESS_UNTESTED",
                base,
                "员工权限和调用未实测",
                "由获授权员工在隔离环境验证",
                item,
                "测试负责人",
                "UNVERIFIED",
            )
    add(
        "RUNTIME_UNVERIFIED",
        "/runtime_profile",
        "未验证运行副本",
        "在隔离实例复核",
        role="平台管理员",
        severity="UNVERIFIED",
    )
    return sorted(
        findings,
        key=lambda f: (
            ["BLOCKER", "WARNING", "UNVERIFIED"].index(f["severity"]),
            f["path"],
            f["code"],
        ),
    )
