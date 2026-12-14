import psycopg
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .routers import auth, projects, tasks

app = FastAPI(title="AgencyDesk")
for module in (auth, projects, tasks):
    app.include_router(module.router)


@app.exception_handler(psycopg.errors.IntegrityError)
def integrity_error(_request, _exc):
    return JSONResponse({"detail": "That change conflicts with existing data"}, status_code=409)
