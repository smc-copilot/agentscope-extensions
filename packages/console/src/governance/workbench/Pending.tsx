import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { request } from "../api/client";
import { intentPath, post, bind, explain, type Intent } from "./entry";

export function Pending() {
  const navigate = useNavigate();
  const [rows, set] = useState<Intent[]>([]);
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  useEffect(() => {
    const ac = new AbortController();
    request<Intent[]>(intentPath, { signal: ac.signal })
      .then(set)
      .catch(() => {
        if (!ac.signal.aborted) fail("创建待办读取失败");
      });
    return () => ac.abort();
  }, []);
  async function run(fn: () => Promise<void>) {
    wait(true);
    try {
      await fn();
    } catch (e) {
      fail(explain(e));
    } finally {
      wait(false);
    }
  }
  if (!rows.length && !error) return null;
  return (
    <section className="rounded-lg border p-3 text-sm">
      <strong>我的创建待办</strong>
      {error && <p role="alert">{error}</p>}
      {rows.map((r) => (
        <div key={r.op} className="flex flex-wrap items-center gap-3 py-1">
          <span>
            {r.meta.name} · {new Date(r.created_at).toLocaleString()} ·{" "}
            {
              {
                PREPARED: "未派发",
                IDENTIFIED: "已创建，待关联",
                DISPATCHED: "结果待核对",
                BOUND: "已关联",
                REJECTED: "被拒绝",
              }[r.phase]
            }
          </span>
          {r.phase === "IDENTIFIED" && r.agent_id ? (
            <Button
              disabled={busy}
              size="sm"
              onClick={() =>
                run(async () => {
                  const e = await bind(r.meta, r.agent_id!, r.op);
                  navigate("/experts/" + e.expert_id + "/workbench");
                })
              }
            >
              继续关联
            </Button>
          ) : (
            <Button
              size="sm"
              onClick={() =>
                navigate(
                  r.phase === "PREPARED" ? "/experts/new" : "/experts/adopt",
                  { state: { resume: r.phase === "PREPARED" ? r : undefined } },
                )
              }
            >
              {r.phase === "PREPARED" ? "重新输入原表单" : "核对已有 Agent"}
            </Button>
          )}
          <Button
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() =>
              run(async () => {
                if (confirm("仅关闭此待办，不删除已创建的 Agent。确认关闭？")) {
                  await post(intentPath + "/" + r.op + "/close", {});
                  set(rows.filter((x) => x.op !== r.op));
                }
              })
            }
          >
            关闭待办
          </Button>
        </div>
      ))}
    </section>
  );
}
