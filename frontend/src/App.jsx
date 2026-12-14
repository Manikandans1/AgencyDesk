import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { api, setSession } from "./api";
import Project from "./Project";
import "./styles.css";

const fields = (e) => (e.preventDefault(), Object.fromEntries(new FormData(e.target)));

function SignIn({ onSignIn }) {
  const [error, setError] = useState("");
  const invite = new URLSearchParams(location.search).get("invite");
  async function submit(e) {
    const data = fields(e);
    try {
      if (invite) {
        await api("/invites/accept", { method: "POST", body: { token: invite, password: data.password } });
        return location.assign("/");
      }
      const res = await api("/auth/login", { method: "POST", body: data });
      if (!res.workspaces.length) throw new Error("No workspace for this account in that portal.");
      onSignIn(res);
    } catch (err) {
      setError(err.message);
    }
  }
  return (
    <form className="signin" onSubmit={submit}>
      <h1>{invite ? "Accept your invite" : "AgencyDesk"}</h1>
      {!invite && (<>
        <select name="portal" aria-label="Portal">
          <option value="agency">Agency staff</option>
          <option value="client">Client portal</option>
        </select>
        <input name="email" type="email" placeholder="Email" required />
      </>)}
      <input name="password" type="password" placeholder="Password" minLength={8} required />
      <button>{invite ? "Accept invite" : "Sign in"}</button>
      <p role="alert">{error}</p>
    </form>
  );
}

function Shell({ token, workspaces, onSignOut }) {
  const [workspace, setWorkspace] = useState(workspaces[0]);
  const [projects, setProjects] = useState([]);
  const [selected, setSelected] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setSession({ token, workspace: workspace.id });
    setSelected(null);
    setProjects([]);
    api("/projects").then((list) => (setProjects(list), setSelected(list[0]?.id))).catch((e) => setError(e.message));
  }, [workspace]);

  return (<>
    <header>
      <strong>AgencyDesk</strong>
      <select aria-label="Workspace" onChange={(e) => setWorkspace(workspaces[e.target.value])}>
        {workspaces.map((w, i) => <option key={w.id} value={i}>{w.agency}</option>)}
      </select>
      <select aria-label="Project" value={selected ?? ""} onChange={(e) => setSelected(+e.target.value)}>
        {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
      <button onClick={onSignOut}>Sign out</button>
    </header>
    <p role="alert">{error}</p>
    {selected ? <Project key={`${workspace.id}-${selected}`} id={selected} isClient={workspace.role === "client_user"} />
              : <p>No projects yet.</p>}
  </>);
}

function App() {
  const [auth, setAuth] = useState(null);
  const signOut = () => (setSession({}), setAuth(null));
  return auth ? <Shell {...auth} onSignOut={signOut} /> : <SignIn onSignIn={setAuth} />;
}

createRoot(document.getElementById("root")).render(<App />);
