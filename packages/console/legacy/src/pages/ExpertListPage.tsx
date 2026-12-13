import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Expert, type TaxonomyItem } from "../api";
import { useAuth } from "../auth";

export function ExpertListPage() {
  const { token } = useAuth();
  const [q, setQ] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [folderId, setFolderId] = useState("");
  const [tagId, setTagId] = useState("");
  const [status, setStatus] = useState("");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [items, setItems] = useState<Expert[]>([]);
  const [categories, setCategories] = useState<TaxonomyItem[]>([]);
  const [folders, setFolders] = useState<TaxonomyItem[]>([]);
  const [tags, setTags] = useState<TaxonomyItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    void Promise.all([
      api.listCategories(token),
      api.listFolders(token),
      api.listTags(token),
    ])
      .then(([c, f, t]) => {
        setCategories(c);
        setFolders(f);
        setTags(t);
      })
      .catch((err: Error) => setError(err.message));
  }, [token]);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    void api
      .listExperts(token, {
        q: q || undefined,
        category_id: categoryId || undefined,
        folder_id: folderId || undefined,
        tag_id: tagId || undefined,
        status: status || undefined,
        include_archived: includeArchived,
      })
      .then((data) => {
        if (!cancelled) {
          setItems(data);
          setError(null);
        }
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [token, q, categoryId, folderId, tagId, status, includeArchived]);

  const categoryName = useMemo(() => {
    const map = new Map(categories.map((c) => [c.id, c.name]));
    return (id: string | null) => (id ? map.get(id) || id : "—");
  }, [categories]);

  return (
    <div className="stack">
      <div className="panel stack">
        <div className="row">
          <label style={{ flex: 1 }}>
            搜索名称
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="输入关键词"
            />
          </label>
          <Link to="/create">
            <button type="button">新建专家</button>
          </Link>
        </div>
        <div className="row">
          <label>
            分类
            <select
              value={categoryId}
              onChange={(e) => setCategoryId(e.target.value)}
            >
              <option value="">全部</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            文件夹
            <select
              value={folderId}
              onChange={(e) => setFolderId(e.target.value)}
            >
              <option value="">全部</option>
              {folders.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            标签
            <select value={tagId} onChange={(e) => setTagId(e.target.value)}>
              <option value="">全部</option>
              {tags.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            状态
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">全部</option>
              <option value="draft">draft</option>
              <option value="active">active</option>
              <option value="archived">archived</option>
            </select>
          </label>
          <label className="row" style={{ alignItems: "center", gap: "0.4rem" }}>
            <input
              type="checkbox"
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
            />
            包含已归档
          </label>
        </div>
      </div>
      {error ? <div className="error panel">{error}</div> : null}
      <div className="panel">
        <table className="table">
          <thead>
            <tr>
              <th>名称</th>
              <th>分类</th>
              <th>状态</th>
              <th>Owner</th>
              <th>Agent</th>
              <th>更新</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.expert_id}>
                <td>
                  <Link to={`/experts/${item.expert_id}`}>{item.name}</Link>
                  <div className="muted">{item.description}</div>
                </td>
                <td>{categoryName(item.category_id)}</td>
                <td>
                  <span className="badge">{item.status}</span>
                </td>
                <td>{item.owner_id}</td>
                <td>
                  <code>{item.agent_id}</code>
                </td>
                <td className="muted">
                  {new Date(item.updated_at).toLocaleString()}
                </td>
              </tr>
            ))}
            {items.length === 0 ? (
              <tr>
                <td colSpan={6} className="muted">
                  暂无专家。调整筛选条件，或点击「新建专家」。
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}
