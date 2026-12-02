import logging
from sqlalchemy import inspect, text
from app.core.database import Base, engine

logger = logging.getLogger(__name__)


def _ddl_type(col) -> str:
    t = col.type.__class__.__name__.upper()
    return {"INTEGER": "INTEGER", "FLOAT": "FLOAT", "BOOLEAN": "BOOLEAN", "DATETIME": "DATETIME",
            "JSON": "JSON", "TEXT": "TEXT"}.get(t, "VARCHAR")


def ensure_schema() -> None:
    Base.metadata.create_all(bind=engine)
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing:
                    continue
                default = ""
                if col.default is not None and getattr(col.default, "is_scalar", False):
                    d = col.default.arg
                    default = f" DEFAULT {int(d) if isinstance(d, bool) else (repr(d) if isinstance(d, str) else d)}"
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {_ddl_type(col)}{default}'))
                logger.info("Added column %s.%s", table.name, col.name)
