import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import TaskPanel from "./TaskPanel";

const COLUMNS = { todo: "To do", in_progress: "In progress", review: "Review", done: "Done" };

export default function Project({ id, isClient }) {
  const [tasks, setTasks] = useState([]);
  const [stats, setStats] = useState({ counts: {}, hours: 0 });
  const [openId, setOpenId] = useState(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [list, dashboard] = await Promise.all([
        api(`/projects/${id}/tasks?${new URLSearchParams(query && { q: query })}`),
        api(`/projects/${id}/dashboard`),
      ]);
      setTasks(list);
      setStats(dashboard);
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, [id, query]);
  useEffect(() => { load(); }, [load]);

  async function create(e) {
    e.preventDefault();
    const form = e.target;
    const body = { title: form.title.value, is_internal: !form.visible.checked };
    try {
      await api(`/projects/${id}/tasks`, { method: "POST", body });
      form.reset();
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  const open = tasks.find((t) => t.id === openId);
  return (
    <main>
      <p className="summary">{stats.hours.toFixed(1)} hours logged</p>
      <input placeholder="Search tasks" value={query} onChange={(e) => setQuery(e.target.value)} />
      {!isClient && (
        <form onSubmit={create}>
          <input name="title" placeholder="New task" required />
          <label><input type="checkbox" name="visible" /> Client can see it</label>
          <button>Add task</button>
        </form>
      )}
      <p role="alert">{error}</p>
      <div className="board">
        {Object.entries(COLUMNS).map(([key, label]) => (
          <section key={key}>
            <h2>{label} <small>{stats.counts[key] ?? 0}</small></h2>
            {tasks.filter((t) => t.status === key).map((t) => (
              <button className={t.is_internal ? "card internal" : "card"} key={t.id} onClick={() => setOpenId(t.id)}>
                {t.title}
                <small>{t.priority} priority{t.is_internal && ", internal"}</small>
              </button>
            ))}
          </section>
        ))}
      </div>
      {open && <TaskPanel key={open.id} task={open} columns={COLUMNS} isClient={isClient} onChange={load} />}
    </main>
  );
}
