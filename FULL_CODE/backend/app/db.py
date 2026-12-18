from functools import lru_cache
from uuid import uuid4

from sqlalchemy import MetaData, Table, create_engine, select, text
from sqlalchemy.exc import OperationalError

from .config import database_url


@lru_cache
def engine():
    try:
        return create_engine(
            database_url(),
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=3,
            connect_args={"connect_timeout": 5},
        )
    except (KeyError, ValueError) as error:
        raise OperationalError(None, None, error) from error


@lru_cache
def tables():
    metadata = MetaData(schema="opd")
    names = (
        "accounts",
        "sessions",
        "socket_tickets",
        "departments",
        "doctors",
        "visits",
        "active_assignments",
        "reports",
        "vitals",
        "visit_questions",
        "assessments",
        "alerts",
        "audit_events",
        "visit_registration_details",
        "report_contexts",
        "vital_verifications",
        "reassessment_requests",
    )
    with engine().connect() as connection:
        return {name: Table(name, metadata, autoload_with=connection) for name in names}


class Repository:
    def __init__(self, connection):
        self.connection = connection
        self.connection.execute(text("SET LOCAL TIME ZONE 'UTC'"))

    def table(self, name):
        return tables()[name]

    def matching(self, name, **where):
        table = self.table(name)
        return select(table).filter_by(**where)

    def one(self, name, *, lock=False, **where):
        query = self.matching(name, **where)
        if lock:
            query = query.with_for_update()
        return self.connection.execute(query).mappings().first()

    def rows(self, query):
        return list(self.connection.execute(query).mappings())

    def insert(self, name, **values):
        table = self.table(name)
        if "id" in table.c:
            values.setdefault("id", uuid4())
        query = table.insert().values(**values).returning(*table.c)
        return self.connection.execute(query).mappings().one()

    def update(self, name, where, **values):
        table = self.table(name)
        query = table.update().filter_by(**where).values(**values).returning(*table.c)
        return self.connection.execute(query).mappings().one()

    def delete(self, name, **where):
        self.connection.execute(self.table(name).delete().filter_by(**where))
