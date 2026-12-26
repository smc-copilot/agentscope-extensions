import { useEffect, useState } from "react";
import { BookOpen, Boxes, Cpu, FileLock, Plug, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetFooter,
} from "@/components/ui/sheet";
import { request } from "../api/client";
import { path } from "./entry";
import {
  allKinds,
  kinds,
  keyOf,
  defaultItem,
  type Item,
  type Entry,
  type Kind,
  type Profile,
} from "./data";

const icons = {
  SKILL: Boxes,
  READONLY_ASSET: FileLock,
  KNOWLEDGE: BookOpen,
  MCP: Plug,
  RUNTIME: Cpu,
};
const subtitle = {
  SKILL: "选择已登记的技能版本",
  READONLY_ASSET: "只读规则、数据或脚本，路径限制在受管根内",
  KNOWLEDGE: "按员工可见范围检索 WeKnora",
  MCP: "仅启用批准清单中的工具",
  RUNTIME: "选择已登记环境，不在此录入策略或试连",
};
type Result = { entries: Entry[]; source_state: string; catalog_token: string };
type Props = {
  id: string;
  items: Item[];
  change: (next: Item[], runtime: Profile | null) => void;
  profile: Profile | null;
  disabled: boolean;
};
export function Resources({ id, items, change, disabled, profile }: Props) {
  const [open, show] = useState<Kind | null>(null);
  const [staged, stage] = useState<Item[]>([]);
  const [catalog, load] = useState<Entry[]>([]);
  const [note, hint] = useState("");
  const [q, search] = useState("");
  const [only, filter] = useState(false);
  const [reload, bump] = useState(0);
  const [focus, choose] = useState("");
  useEffect(() => {
    const ac = new AbortController();
    const base = id ? path(id) : "/expert-governance";
    load([]);
    hint("读取目录中…");
    Promise.all(
      allKinds.map((k) =>
        request<Result>(base + "/workbench/catalog?kind=" + k, {
          signal: ac.signal,
        }),
      ),
    )
      .then((results) => {
        if (ac.signal.aborted) return;
        if (
          results.some((r) => r.source_state !== "OK") ||
          new Set(results.map((r) => r.catalog_token)).size !== 1
        ) {
          hint("目录未配置、已变化或暂不可核实。请联系资源管理员。");
          return;
        }
        load(results.flatMap((x) => x.entries));
        hint("");
      })
      .catch(() => {
        if (!ac.signal.aborted) hint("目录读取失败，请检查权限。");
      });
    return () => ac.abort();
  }, [id, reload]);
  const lookup = (i: Item) => catalog.find((e) => keyOf(e) === keyOf(i));
  const matching = (e: Entry) => staged.find((i) => keyOf(i) === keyOf(e));
  const currentRuntime = staged.find((t) => t.kind === "RUNTIME");
  const conflicts = (entry: Entry) =>
    entry.kind === "RUNTIME" && !!currentRuntime && !matching(entry);
  function apply(next: Item[]) {
    const runtime = next.find((t) => t.kind === "RUNTIME");
    if (!runtime) return change(next, null);
    if (items.some((t) => t.item_id === runtime.item_id)) {
      return change(next, profile);
    }
    const entry = lookup(runtime);
    if (!entry) {
      hint("目录已变化，请重新选择运行环境。");
      return;
    }
    change(next, entry.runtime_profile ?? {
      image_digest: "",
      dependency_lock_ref: "",
      mount_policy_ref: "",
      egress_policy_ref: "",
    });
  }
  function begin(k: Kind, f = "") {
    stage(items);
    search("");
    filter(false);
    show(k);
    choose(f);
    bump((n) => n + 1);
  }
  function close() {
    if (
      JSON.stringify(items) === JSON.stringify(staged) ||
      confirm("放弃本次尚未应用的选择？")
    )
      show(null);
  }
  function remove(i: Item, list: Item[], save: (next: Item[]) => void) {
    if (list.some((x) => x.depends_on.includes(i.item_id))) {
      alert("该项仍被其他资源依赖，请先处理引用。");
      return;
    }
    save(list.filter((x) => x.item_id !== i.item_id));
  }
  function modify(i: Item, patch: Partial<Item>) {
    stage(
      staged.map((x) => (x.item_id === i.item_id ? { ...x, ...patch } : x)),
    );
  }
  const rows = catalog.filter(
    (e) =>
      e.kind === open &&
      (!only || matching(e)) &&
      [e.name, e.resource_ref, e.description, e.version, e.source]
        .join(" ")
        .toLowerCase()
        .includes(q.trim().toLowerCase()),
  );
  const selected = rows.find((e) => keyOf(e) === focus) ?? rows[0];
  const i = selected && matching(selected);
  const invalid = staged.find(
    (t) => t.kind === "MCP" && !t.config.tools?.length,
  );
  return (
    <div className="space-y-4" id="capabilities">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">能力配置</h2>
        <span className="text-xs text-muted-foreground">
          已选 {items.length} 项
        </span>
      </div>
      {allKinds.map((k) => {
        const Icon = icons[k];
        const group = items.filter((t) => t.kind === k);
        return (
          <section key={k} className="rounded-xl border p-4 space-y-3">
            <div className="flex items-center justify-between gap-1">
              <h3 className="flex items-center gap-2 font-medium">
                <Icon size={17} />
                {kinds[k]} · {group.length}
              </h3>
              <Button
                variant="outline"
                size="sm"
                aria-label={"添加" + kinds[k]}
                disabled={disabled}
                onClick={() => begin(k)}
              >
                <Plus />
                添加
              </Button>
            </div>
            <p className="text-xs text-muted-foreground">{subtitle[k]}</p>
            {group.map((t) => (
              <div
                key={t.item_id}
                className="flex gap-2 items-center border-t pt-3"
              >
                <button
                  className="min-w-0 flex-1 text-left hover:underline"
                  disabled={disabled}
                  onClick={() => begin(k, keyOf(t))}
                >
                  <p className="break-words">
                    {lookup(t)?.name ?? t.resource_ref} · {t.version}
                  </p>
                  <span className="text-xs text-muted-foreground">
                    {t.required ? "必选" : "可选"} ·{" "}
                    {k === "MCP"
                      ? t.config.tools?.join("、")
                      : k === "KNOWLEDGE"
                        ? t.config.scope === "full"
                          ? "只读全文"
                          : "检索片段"
                        : t.source}
                    {!lookup(t) && " · 待核对"}
                  </span>
                </button>
                <Button
                  size="icon"
                  variant="ghost"
                  disabled={disabled}
                  aria-label={"移除" + t.resource_ref}
                  onClick={() => remove(t, items, apply)}
                >
                  <Trash2 />
                </Button>
              </div>
            ))}
          </section>
        );
      })}
      <p className="text-xs text-muted-foreground">
        应用选择只更新当前表单。员工的可用权限仍须在运行时核验。
      </p>
      <Sheet
        open={!!open}
        onOpenChange={(v) => {
          if (!v) close();
        }}
      >
        <SheetContent className="w-full sm:max-w-3xl gap-0">
          <SheetHeader>
            <SheetTitle>添加能力</SheetTitle>
            <SheetDescription>
              可跨分类选择，确认后一起带回表单。
            </SheetDescription>
          </SheetHeader>
          <nav className="flex flex-wrap gap-2 px-4">
            {allKinds.map((k) => (
              <Button
                size="sm"
                key={k}
                variant={k === open ? "default" : "outline"}
                onClick={() => {
                  show(k);
                  choose("");
                  search("");
                }}
              >
                {kinds[k]} · {staged.filter((x) => x.kind === k).length}
              </Button>
            ))}
          </nav>
          <div className="flex gap-3 items-center p-4">
            <Input
              value={q}
              placeholder="搜索名称、标识或版本"
              onChange={(e) => search(e.target.value)}
            />
            <label className="shrink-0">
              <input
                type="checkbox"
                checked={only}
                onChange={(e) => filter(e.target.checked)}
              />{" "}
              仅看已选
            </label>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 flex-1 min-h-0 border-y overflow-y-auto text-sm">
            <div className="p-3 space-y-2 sm:border-r sm:overflow-y-auto">
              {note ? (
                <div>
                  {note}
                  <Button variant="ghost" onClick={() => bump((n) => n + 1)}>
                    重新读取
                  </Button>
                </div>
              ) : !rows.length ? (
                "没有匹配的可选资源"
              ) : null}
              {open === "RUNTIME" && currentRuntime && (
                <p className="text-muted-foreground text-xs">
                  仅可选择一个运行环境。更换前请先取消已选环境。
                </p>
              )}
              {rows.map((e) => (
                <div
                  key={keyOf(e)}
                  className={
                    "flex items-center gap-3 rounded-lg p-3 " +
                    (e === selected ? "bg-muted" : "")
                  }
                >
                  <input
                    type="checkbox"
                    aria-label={"选择" + e.name}
                    disabled={conflicts(e)}
                    checked={!!matching(e)}
                    onChange={() => {
                      choose(keyOf(e));
                      const found = matching(e);
                      if (found) remove(found, staged, stage);
                      else stage([...staged, defaultItem(e, staged.length)]);
                    }}
                  />
                  <button
                    className="flex-1 text-left break-words"
                    onClick={() => choose(keyOf(e))}
                  >
                    <b>{e.name}</b>
                    <p className="text-xs text-muted-foreground">
                      {e.source} · {e.version}
                    </p>
                  </button>
                </div>
              ))}
            </div>
            <div className="p-5 space-y-4 sm:overflow-y-auto break-words">
              {selected && (
                <>
                  <h3 className="font-semibold">
                    {selected.name} · {selected.version}
                  </h3>
                  <p>{selected.description || selected.resource_ref}</p>
                  {selected.kind === "SKILL" && (
                    <>
                      <p>登记摘要 · {selected.digest || "未核实"}</p>
                      <p>
                        依赖 ·{" "}
                        {selected.dependencies.join("、") || "目录未声明"}
                      </p>
                    </>
                  )}
                  {i ? (
                    <>
                      <label className="block">
                        <input
                          type="checkbox"
                          checked={i.required}
                          onChange={(e) =>
                            modify(i, { required: e.target.checked })
                          }
                        />{" "}
                        设为必选
                      </label>
                      {i.kind === "KNOWLEDGE" && (
                        <>
                          <p>
                            员工身份 ·
                            只读。实际范围取所选集合与员工授权的交集。
                          </p>
                          <label className="block">
                            <input
                              type="radio"
                              checked={i.config.scope !== "full"}
                              onChange={() =>
                                modify(i, {
                                  config: { ...i.config, scope: "passages" },
                                })
                              }
                            />{" "}
                            检索片段
                          </label>
                          <label className="block">
                            <input
                              type="radio"
                              disabled={!selected.allow_full}
                              checked={i.config.scope === "full"}
                              onChange={() =>
                                modify(i, {
                                  config: { ...i.config, scope: "full" },
                                })
                              }
                            />{" "}
                            读取全文{!selected.allow_full && "（此库未开放）"}
                          </label>
                          <Textarea
                            placeholder="填写检索用途"
                            value={i.config.purpose ?? ""}
                            onChange={(e) =>
                              modify(i, {
                                config: {
                                  ...i.config,
                                  purpose: e.target.value,
                                },
                              })
                            }
                          />
                        </>
                      )}
                      {i.kind === "MCP" && (
                        <>
                          <p>员工身份 · 至少选择一个工具。连接未实测。</p>
                          {selected.tools.map((t) => (
                            <label key={t} className="block">
                              <input
                                type="checkbox"
                                checked={i.config.tools?.includes(t) ?? false}
                                onChange={(e) =>
                                  modify(i, {
                                    config: {
                                      ...i.config,
                                      tools: e.target.checked
                                        ? [...(i.config.tools ?? []), t]
                                        : i.config.tools?.filter(
                                            (x) => x !== t,
                                          ),
                                    },
                                  })
                                }
                              />{" "}
                              {t}
                            </label>
                          ))}
                        </>
                      )}
                    </>
                  ) : (
                    <Button
                      disabled={conflicts(selected)}
                      onClick={() =>
                        stage([...staged, defaultItem(selected, staged.length)])
                      }
                    >
                      加入已选
                    </Button>
                  )}
                </>
              )}
            </div>
          </div>
          <SheetFooter className="gap-2">
            <div className="flex flex-wrap gap-1 max-h-28 overflow-auto">
              {staged.map((t) => (
                <Button
                  key={t.item_id}
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    show(t.kind);
                    search("");
                    choose(keyOf(t));
                  }}
                >
                  {lookup(t)?.name ?? t.resource_ref}
                </Button>
              ))}
            </div>
            {invalid && (
              <p role="alert">
                请为 {lookup(invalid)?.name ?? invalid.resource_ref} 选择工具
              </p>
            )}
            <div className="flex justify-end gap-3">
              <Button variant="outline" onClick={close}>
                取消
              </Button>
              <Button
                disabled={disabled || !!invalid}
                onClick={() => {
                  apply(staged);
                  show(null);
                }}
              >
                应用选择（{staged.length}）
              </Button>
            </div>
          </SheetFooter>
        </SheetContent>
      </Sheet>
    </div>
  );
}
