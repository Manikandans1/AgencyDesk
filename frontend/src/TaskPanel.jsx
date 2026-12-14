import { useEffect, useState } from "react";
import { api } from "./api";

export default function TaskPanel({ task, columns, isClient, onChange }) {
  const [comments, setComments] = useState([]);
  const [files, setFiles] = useState([]);
  const [error, setError] = useState("");
  const base = `/tasks/${task.id}`;

  const load = async () => {
    setComments(await api(`${base}/comments`));
    setFiles(await api(`${base}/files`));
  };
  const run = async (action) => {
    try {
      await action();
      await load();
      onChange();
      setError("");
    } catch (e) {
      setError(e.message);
    }
  };
  useEffect(() => { load().catch((e) => setError(e.message)); }, []);

  const submit = (handler) => (e) => {
    e.preventDefault();
    const form = e.target;
    run(async () => (await handler(new FormData(form)), form.reset()));
  };
  const download = (file) => run(async () => {
    const url = URL.createObjectURL(await api(`/files/${file.id}`));
    Object.assign(document.createElement("a"), { href: url, download: file.name }).click();
    URL.revokeObjectURL(url);
  });

  return (
    <aside>
      <h2>{task.title}</h2>
      <p role="alert">{error}</p>
      {!isClient && (<>
        <select aria-label="Status" value={task.status}
          onChange={(e) => run(() => api(base, { method: "PATCH", body: { status: e.target.value } }))}>
          {Object.entries(columns).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <form onSubmit={submit((d) => api(`${base}/time`, { method: "POST", body: Object.fromEntries(d) }))}>
          <input name="minutes" type="number" min="1" max="1440" placeholder="Minutes" required />
          <input name="work_date" type="date" required />
          <input name="note" placeholder="Note" />
          <button>Log time</button>
        </form>
      </>)}

      <h3>Files</h3>
      {files.map((f) => (
        <p key={f.id}>
          <button onClick={() => download(f)}>{f.name}</button> {f.approval.replace("_", " ")}
          {isClient && ["approved", "needs_changes"].map((approval) => (
            <button key={approval} onClick={() => run(() => api(`/files/${f.id}/approval`, { method: "PATCH", body: { approval } }))}>
              {approval === "approved" ? "Approve" : "Request changes"}
            </button>
          ))}
        </p>
      ))}
      {!isClient && (
        <form onSubmit={submit((d) => (d.set("is_internal", !d.has("visible")), api(`${base}/files`, { method: "POST", body: d })))}>
          <input name="file" type="file" required />
          <label><input type="checkbox" name="visible" /> Client can see it</label>
          <button>Upload file</button>
        </form>
      )}

      <h3>Comments</h3>
      {comments.map((c) => (
        <p key={c.id} className={c.is_internal ? "internal" : ""}><strong>{c.author}</strong> {c.body}</p>
      ))}
      <form onSubmit={submit((d) => api(`${base}/comments`, { method: "POST", body: { body: d.get("body"), is_internal: !isClient && !d.has("visible") } }))}>
        <input name="body" placeholder="Write a comment" required />
        {!isClient && <label><input type="checkbox" name="visible" /> Client can see it</label>}
        <button>Post comment</button>
      </form>
    </aside>
  );
}
