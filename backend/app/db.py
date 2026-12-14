import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

URL = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5435/agencydesk")


@contextmanager
def transaction():
    """Commits on success, rolls back on any exception."""
    with psycopg.connect(URL, row_factory=dict_row) as conn:
        yield conn
