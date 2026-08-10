# AGENTS

## Commands

- Tests: `uv run pytest`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`
- Type checking: `uv run ty check .`
- Coverage: `uv run coverage run -m pytest && uv run coverage report`

## Architecture

AirPostgres implements Air core's `AirModelBackend` protocol. Model
definitions, validation, naming, and public CRUD methods belong in Air.
Asyncpg connections, PostgreSQL SQL, lookup translation, transactions, and
schema management belong here.

Do not add PostgreSQL-specific code or asyncpg imports back to Air core.
