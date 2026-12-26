from contextlib import contextmanager
import psycopg
from app.config import settings


@contextmanager
def get_conn():
    with psycopg.connect(settings.database_url) as conn:
        yield conn
