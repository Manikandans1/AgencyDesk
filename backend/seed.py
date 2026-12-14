"""Resets the database, applies migrations and loads demo data. Destroys existing data."""
from pathlib import Path

from app.db import transaction
from app.routers.auth import hash_password


def seed() -> None:
    with transaction() as db:
        def add(sql, *args):
            return db.execute(sql + " RETURNING id", args).fetchone()["id"]

        db.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        for migration in sorted(Path(__file__).parent.glob("migrations/*.sql")):
            db.execute(migration.read_text())
        password = hash_password("password123")
        users = {e: add("INSERT INTO users (email,password_hash) VALUES (%s,%s)", e, password)
                 for e in ("admin@north.test", "member@north.test", "admin@blue.test", "sam@client.test")}
        for agency_name, admin, extra in (("Northwind", "admin@north.test", "member@north.test"),
                                          ("Bluepeak", "admin@blue.test", "sam@client.test")):
            agency = add("INSERT INTO agencies (name) VALUES (%s)", agency_name)
            client = add("INSERT INTO clients (agency_id,name) VALUES (%s,%s)", agency, agency_name + " client")

            def join(email, role, client_id=None):
                return add("INSERT INTO memberships (agency_id,user_id,role,client_id) VALUES (%s,%s,%s,%s)",
                           agency, users[email], role, client_id)

            join(admin, "agency_admin")
            member = join(extra, "agency_member")
            if agency_name == "Northwind":  # sam: client here, staff at Bluepeak
                join("sam@client.test", "client_user", client)
            project = add("INSERT INTO projects (agency_id,client_id,name) VALUES (%s,%s,%s)",
                          agency, client, agency_name + " website")
            db.execute("INSERT INTO project_members VALUES (%s,%s,%s,'agency_member')", (agency, project, member))
            for title, internal in (("Homepage design", False), ("Margin review", True)):
                task = add("INSERT INTO tasks (agency_id,project_id,title,status,assignee_id,is_internal) "
                           "VALUES (%s,%s,%s,'in_progress',%s,%s)", agency, project, title, member, internal)
                add("INSERT INTO time_entries (agency_id,task_id,author_id,minutes,work_date) "
                    "VALUES (%s,%s,%s,60,current_date)", agency, task, member)


if __name__ == "__main__":
    seed()
    print("Seeded. All passwords: password123")
