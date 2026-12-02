"""Alembic migrations: the only way the schema is created or changed (CLAUDE.md "Database").

Run them with ``make migrate`` (``foresight-migrate upgrade head``). Author a new revision with
``uv run foresight-migrate revision --autogenerate --rev-id NNNN -m "short description"``, then
review the generated file: autogenerate does not see check constraints or triggers.
"""
