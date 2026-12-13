import { useEffect, useState, type FormEvent } from "react";
import { api, type TaxonomyItem } from "../api";
import { useAuth } from "../auth";

export function TaxonomyPage() {
  const { token } = useAuth();
  const [categories, setCategories] = useState<TaxonomyItem[]>([]);
  const [folders, setFolders] = useState<TaxonomyItem[]>([]);
  const [tags, setTags] = useState<TaxonomyItem[]>([]);
  const [catName, setCatName] = useState("");
  const [folderName, setFolderName] = useState("");
  const [folderCategoryId, setFolderCategoryId] = useState("");
  const [tagName, setTagName] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    if (!token) return;
    const [c, f, t] = await Promise.all([
      api.listCategories(token),
      api.listFolders(token),
      api.listTags(token),
    ]);
    setCategories(c);
    setFolders(f);
    setTags(t);
  }

  useEffect(() => {
    void refresh().catch((err: Error) => setError(err.message));
  }, [token]);

  async function runAction(action: () => Promise<unknown>) {
    setError(null);
    try {
      await action();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function addCategory(event: FormEvent) {
    event.preventDefault();
    if (!token) return;
    await runAction(async () => {
      await api.createCategory(token, catName);
      setCatName("");
    });
  }

  async function addFolder(event: FormEvent) {
    event.preventDefault();
    if (!token) return;
    await runAction(async () => {
      await api.createFolder(
        token,
        folderName,
        folderCategoryId || undefined,
      );
      setFolderName("");
    });
  }

  async function addTag(event: FormEvent) {
    event.preventDefault();
    if (!token) return;
    await runAction(async () => {
      await api.createTag(token, tagName);
      setTagName("");
    });
  }

  const categoryName = (id: string | null | undefined) => {
    if (!id) return "—";
    return categories.find((c) => c.id === id)?.name || id;
  };

  return (
    <div className="stack">
      {error ? <div className="panel error">{error}</div> : null}
      <section className="panel stack">
        <h2>分类</h2>
        <form className="row" onSubmit={(e) => void addCategory(e)}>
          <input
            value={catName}
            onChange={(e) => setCatName(e.target.value)}
            placeholder="新分类名"
            required
          />
          <button type="submit">新增</button>
        </form>
        <ul>
          {categories.map((c) => (
            <li key={c.id} className="row">
              <span>{c.name}</span>
              <button
                type="button"
                className="danger"
                onClick={() =>
                  void runAction(() => api.deleteCategory(token!, c.id))
                }
              >
                删除
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section className="panel stack">
        <h2>文件夹</h2>
        <form className="row" onSubmit={(e) => void addFolder(e)}>
          <input
            value={folderName}
            onChange={(e) => setFolderName(e.target.value)}
            placeholder="新文件夹名"
            required
          />
          <select
            value={folderCategoryId}
            onChange={(e) => setFolderCategoryId(e.target.value)}
          >
            <option value="">（无分类）</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <button type="submit">新增</button>
        </form>
        <ul>
          {folders.map((f) => (
            <li key={f.id} className="row">
              <span>
                {f.name}
                <span className="muted"> · {categoryName(f.category_id)}</span>
              </span>
              <button
                type="button"
                className="danger"
                onClick={() =>
                  void runAction(() => api.deleteFolder(token!, f.id))
                }
              >
                删除
              </button>
            </li>
          ))}
        </ul>
      </section>
      <section className="panel stack">
        <h2>标签</h2>
        <form className="row" onSubmit={(e) => void addTag(e)}>
          <input
            value={tagName}
            onChange={(e) => setTagName(e.target.value)}
            placeholder="新标签名"
            required
          />
          <button type="submit">新增</button>
        </form>
        <ul>
          {tags.map((t) => (
            <li key={t.id} className="row">
              <span>{t.name}</span>
              <button
                type="button"
                className="danger"
                onClick={() =>
                  void runAction(() => api.deleteTag(token!, t.id))
                }
              >
                删除
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
