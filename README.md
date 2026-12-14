# AgencyDesk
Needs Docker, Python 3.11+ and Node 18+.

    docker compose up -d --wait
    cd backend && python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    python seed.py                      # resets the DB, runs migrations, seeds
    uvicorn app.main:app --reload       # API docs at http://localhost:8000/docs

In a second terminal: `cd frontend && npm install && npm run dev`, then open http://localhost:5173.

Tests (these reset the database): `cd backend && python -m pytest`

| Email (password `password123`) | Portal | Role |
|---|---|---|
| admin@north.test | Agency | Northwind admin |
| member@north.test | Agency | Northwind member |
| sam@client.test | Client | Northwind client |
| sam@client.test | Agency | Bluepeak member |
| admin@blue.test | Agency | Bluepeak admin |

Invites, clients, projects and member management are API-only (use `/docs`).
`POST /invites` returns a token; open `http://localhost:5173/?invite=TOKEN`.
Set `JWT_SECRET` before any real deployment. The database user must be allowed to create roles.
