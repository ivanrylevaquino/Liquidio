"""database/schema.sql must describe exactly what the migrations build."""
import importlib.util
import os
import subprocess
import sys

from sqlalchemy import create_engine, inspect

from backend.app.models import Base

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _describe(url: str) -> dict:
    insp = inspect(create_engine(url))
    out = {}
    for t in insp.get_table_names():
        if t == "alembic_version":
            continue
        out[t] = {
            "columns": {c["name"]: (str(c["type"]), c["nullable"], None if c["default"] is None else str(c["default"]))
                        for c in insp.get_columns(t)},
            "pk": tuple(insp.get_pk_constraint(t)["constrained_columns"]),
            "fks": sorted((fk.get("name") or "", tuple(fk["constrained_columns"]), fk["referred_table"],
                           tuple(fk["referred_columns"])) for fk in insp.get_foreign_keys(t)),
            "indexes": sorted((i["name"], tuple(i["column_names"]), bool(i["unique"])) for i in insp.get_indexes(t)),
            "unique": sorted(tuple(u["column_names"]) for u in insp.get_unique_constraints(t)),
        }
    return out


def test_models_match_migrations(tmp_path):
    migrated = tmp_path / "migrated.db"
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{migrated}", JWT_SECRET="x" * 40)
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=REPO_ROOT, env=env,
                   check=True, capture_output=True)
    from_models = tmp_path / "models.db"
    Base.metadata.create_all(create_engine(f"sqlite:///{from_models}"))
    assert _describe(f"sqlite:///{migrated}") == _describe(f"sqlite:///{from_models}")


def test_schema_sql_is_up_to_date():
    spec = importlib.util.spec_from_file_location("export_schema", os.path.join(REPO_ROOT, "scripts", "export_schema.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with open(os.path.join(REPO_ROOT, "database", "schema.sql"), encoding="utf-8") as f:
        current = f.read()
    assert current == module.render(), "database/schema.sql is stale: run scripts/export_schema.py"
    for table in Base.metadata.tables:
        assert f"CREATE TABLE {table} (" in current
        assert f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;" in current
