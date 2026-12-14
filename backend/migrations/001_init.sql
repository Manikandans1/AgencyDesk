CREATE TABLE users (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email text NOT NULL UNIQUE CHECK (email = lower(email)),
  password_hash text NOT NULL
);
CREATE TABLE agencies (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, name text NOT NULL UNIQUE);
CREATE TABLE clients (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agency_id bigint NOT NULL REFERENCES agencies,
  name text NOT NULL,
  UNIQUE (agency_id, id)
);
-- Identity is global (users); role and tenant live on the membership.
CREATE TABLE memberships (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agency_id bigint NOT NULL REFERENCES agencies,
  user_id bigint NOT NULL REFERENCES users,
  role text NOT NULL CHECK (role IN ('agency_admin','agency_member','client_user')),
  client_id bigint,
  UNIQUE (agency_id, user_id),
  UNIQUE (agency_id, id),
  UNIQUE (agency_id, id, role),
  FOREIGN KEY (agency_id, client_id) REFERENCES clients (agency_id, id),
  CHECK ((role = 'client_user') = (client_id IS NOT NULL))
);
CREATE TABLE projects (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agency_id bigint NOT NULL,
  client_id bigint NOT NULL,
  name text NOT NULL,
  UNIQUE (agency_id, id),
  FOREIGN KEY (agency_id, client_id) REFERENCES clients (agency_id, id)
);
CREATE TABLE project_members (
  agency_id bigint NOT NULL,
  project_id bigint NOT NULL,
  membership_id bigint NOT NULL,
  member_role text NOT NULL CHECK (member_role <> 'client_user'),
  PRIMARY KEY (project_id, membership_id),
  FOREIGN KEY (agency_id, project_id) REFERENCES projects (agency_id, id),
  FOREIGN KEY (agency_id, membership_id, member_role)
    REFERENCES memberships (agency_id, id, role) ON UPDATE CASCADE
);
CREATE TABLE tasks (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agency_id bigint NOT NULL,
  project_id bigint NOT NULL,
  title text NOT NULL CHECK (title <> ''),
  status text NOT NULL DEFAULT 'todo' CHECK (status IN ('todo','in_progress','review','done')),
  priority text NOT NULL DEFAULT 'medium' CHECK (priority IN ('low','medium','high')),
  assignee_id bigint,
  due_date date,
  is_internal boolean NOT NULL DEFAULT true,
  UNIQUE (agency_id, id),
  FOREIGN KEY (agency_id, project_id) REFERENCES projects (agency_id, id),
  -- An assignee must belong to the project; removing them unassigns the task.
  FOREIGN KEY (project_id, assignee_id)
    REFERENCES project_members (project_id, membership_id) ON DELETE SET NULL (assignee_id)
);
CREATE TABLE comments (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agency_id bigint NOT NULL,
  task_id bigint NOT NULL,
  author_id bigint NOT NULL,
  body text NOT NULL CHECK (body <> ''),
  is_internal boolean NOT NULL DEFAULT true,
  FOREIGN KEY (agency_id, task_id) REFERENCES tasks (agency_id, id),
  FOREIGN KEY (agency_id, author_id) REFERENCES memberships (agency_id, id)
);
CREATE TABLE files (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agency_id bigint NOT NULL,
  task_id bigint NOT NULL,
  uploader_id bigint NOT NULL,
  name text NOT NULL,
  content bytea NOT NULL CHECK (octet_length(content) <= 5242880),
  is_internal boolean NOT NULL DEFAULT true,
  approval text NOT NULL DEFAULT 'pending' CHECK (approval IN ('pending','approved','needs_changes')),
  decided_by bigint,
  FOREIGN KEY (agency_id, task_id) REFERENCES tasks (agency_id, id),
  FOREIGN KEY (agency_id, uploader_id) REFERENCES memberships (agency_id, id),
  FOREIGN KEY (agency_id, decided_by) REFERENCES memberships (agency_id, id)
);
CREATE TABLE time_entries (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agency_id bigint NOT NULL,
  task_id bigint NOT NULL,
  author_id bigint NOT NULL,
  minutes int NOT NULL CHECK (minutes BETWEEN 1 AND 1440),
  note text NOT NULL DEFAULT '',
  work_date date NOT NULL,
  FOREIGN KEY (agency_id, task_id) REFERENCES tasks (agency_id, id),
  FOREIGN KEY (agency_id, author_id) REFERENCES memberships (agency_id, id)
);
CREATE TABLE invites (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  agency_id bigint NOT NULL REFERENCES agencies,
  email text NOT NULL CHECK (email = lower(email)),
  role text NOT NULL CHECK (role IN ('agency_admin','agency_member','client_user')),
  client_id bigint,
  token_hash text NOT NULL UNIQUE,
  expires_at timestamptz NOT NULL,
  accepted_at timestamptz,
  FOREIGN KEY (agency_id, client_id) REFERENCES clients (agency_id, id),
  CHECK ((role = 'client_user') = (client_id IS NOT NULL))
);
CREATE UNIQUE INDEX one_pending_invite ON invites (agency_id, email) WHERE accepted_at IS NULL;

-- Second line of defence: tenant requests run as a role that row-level security applies to.
DO $$
DECLARE t text;
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agencydesk_app') THEN
    CREATE ROLE agencydesk_app NOLOGIN;
  END IF;
  GRANT USAGE ON SCHEMA public TO agencydesk_app;
  GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO agencydesk_app;
  FOREACH t IN ARRAY ARRAY['clients','memberships','projects','project_members','tasks',
                           'comments','files','time_entries','invites'] LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('CREATE POLICY tenant ON %I USING
      (agency_id = nullif(current_setting(''app.agency_id'', true), '''')::bigint)', t);
  END LOOP;
END $$;
