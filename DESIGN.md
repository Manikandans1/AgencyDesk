# Design

**Tenant isolation.** Every tenant-owned row carries `agency_id`. Child tables use composite foreign keys such as `(agency_id, task_id)`, so a row cannot point at another agency's parent. Tenant requests also run as `agencydesk_app` with `app.agency_id` set for the transaction, and row-level security hides other agencies even if a query forgets its filter. RLS covers tenants only; project and client scoping is in application code. Login and invite acceptance run outside RLS because no tenant is chosen yet.

**Internal content.** `access.py` is the single task and project visibility rule, used by lists, search, dashboard and every child route. Comments and files also filter their own flag, and are never more visible than their task. Flags default to internal. Client comments are forced client-visible.

**Identity.** `users` is a global login. `memberships(agency_id, user_id, role, client_id)` holds role per agency, and each request names one membership, verified against the token. Limit: one role per person per agency.

**Edge case: removing a member.** `tasks(project_id, assignee_id)` references `project_members` with `ON DELETE SET NULL (assignee_id)`, so a non-member can never be an assignee. In the same transaction, their in-progress tasks return to `todo`. Time entries and comments are kept. Admins must also be project members to be assigned.

**Invites.** A partial unique index allows one pending invite per email and agency, so resending rotates the token. Accepting locks the row.

**Timeline/Gantt (discussion).** Add `start_date` to tasks and a `task_dependencies` table with the same composite keys, reject cycles on write, and reuse the task filter so clients never see internal bars or links.
