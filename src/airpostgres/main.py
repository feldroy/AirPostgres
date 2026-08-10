"""PostgreSQL implementation of Air's backend-neutral model contract."""

from __future__ import annotations

import typing
from contextlib import asynccontextmanager
from contextvars import ContextVar
from datetime import datetime
from types import UnionType
from typing import TYPE_CHECKING, Any, get_args, get_origin
from uuid import UUID

from air import AirModel, clear_model_backend, registered_models, set_model_backend
from air.field import PrimaryKey
from air.model import Predicate, Query

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterable, Mapping, Sequence

    from pydantic.fields import FieldInfo


_PY_TO_PG: dict[type, str] = {
    str: "TEXT",
    int: "INTEGER",
    float: "DOUBLE PRECISION",
    bool: "BOOLEAN",
    datetime: "TIMESTAMP WITH TIME ZONE",
    UUID: "UUID",
}

_LOOKUP_OPS: dict[str, str] = {
    "gt": ">",
    "gte": ">=",
    "lt": "<",
    "lte": "<=",
}

_current_connection: ContextVar[Any | None] = ContextVar(
    "airpostgres_current_connection",
    default=None,
)


def _is_optional(annotation: Any) -> bool:
    origin = get_origin(annotation)
    if origin is UnionType:
        return type(None) in get_args(annotation)
    if origin is typing.Union:
        return type(None) in get_args(annotation)
    return False


def _unwrap_optional(annotation: Any) -> Any:
    args = [arg for arg in get_args(annotation) if arg is not type(None)]
    return args[0] if len(args) == 1 else annotation


def _is_primary_key(field_info: FieldInfo) -> bool:
    return any(isinstance(metadata, PrimaryKey) for metadata in field_info.metadata)


def _pg_type(python_type: type) -> str:
    if python_type not in _PY_TO_PG:
        supported = ", ".join(type_.__name__ for type_ in _PY_TO_PG)
        msg = f"No PostgreSQL type mapping for {python_type!r}. Supported types: {supported}"
        raise TypeError(msg)
    return _PY_TO_PG[python_type]


def _column_defs(model: type[AirModel]) -> list[str]:
    columns: list[str] = []
    for field_name, field_info in model.model_fields.items():
        annotation = field_info.annotation
        if _is_primary_key(field_info):
            columns.append(f'"{field_name}" BIGSERIAL PRIMARY KEY')
            continue

        base_type = _unwrap_optional(annotation) if _is_optional(annotation) else annotation
        postgres_type = _pg_type(base_type)
        nullable = _is_optional(annotation) if annotation else False
        constraint = " NOT NULL" if field_info.is_required() and not nullable else ""
        columns.append(f'"{field_name}" {postgres_type}{constraint}')
    return columns


def _create_table_sql(model: type[AirModel]) -> str:
    columns = ", ".join(_column_defs(model))
    return f'CREATE TABLE IF NOT EXISTS "{model.database_table()}" ({columns})'


def _add_column_sql(model: type[AirModel], field_name: str) -> str:
    field_info = model.model_fields[field_name]
    annotation = field_info.annotation
    base_type = _unwrap_optional(annotation) if _is_optional(annotation) else annotation
    return f'ALTER TABLE "{model.database_table()}" ADD COLUMN "{field_name}" {_pg_type(base_type)}'


def _where(predicates: Sequence[Predicate], *, start_idx: int = 1) -> tuple[list[str], list[Any]]:
    """Translate a backend-neutral AirModel query into PostgreSQL clauses."""
    conditions: list[str] = []
    values: list[Any] = []
    parameter_index = start_idx

    for predicate in predicates:
        field = predicate.field
        lookup = predicate.lookup
        value = predicate.value
        if lookup == "exact":
            conditions.append(f'"{field}" = ${parameter_index}')
            values.append(value)
            parameter_index += 1
        elif lookup in _LOOKUP_OPS:
            conditions.append(f'"{field}" {_LOOKUP_OPS[lookup]} ${parameter_index}')
            values.append(value)
            parameter_index += 1
        elif lookup == "contains":
            conditions.append(f"\"{field}\" LIKE '%' || ${parameter_index} || '%'")
            values.append(value)
            parameter_index += 1
        elif lookup == "icontains":
            conditions.append(f"\"{field}\" ILIKE '%' || ${parameter_index} || '%'")
            values.append(value)
            parameter_index += 1
        elif lookup == "in":
            conditions.append(f'"{field}" = ANY(${parameter_index})')
            values.append(value)
            parameter_index += 1
        elif lookup == "isnull":
            conditions.append(f'"{field}" IS NULL' if value else f'"{field}" IS NOT NULL')
        else:
            msg = f"Unsupported AirModel lookup: {lookup}"
            raise ValueError(msg)

    return conditions, values


def _with_ordering_and_window(sql: str, query: Query) -> str:
    if query.order_by is not None:
        if query.order_by.startswith("-"):
            sql += f' ORDER BY "{query.order_by[1:]}" DESC'
        else:
            sql += f' ORDER BY "{query.order_by}" ASC'
    if query.limit is not None:
        sql += f" LIMIT {query.limit}"
    if query.offset is not None:
        sql += f" OFFSET {query.offset}"
    return sql


async def _get_existing_columns(pool: Any, table_name: str) -> set[str]:
    rows = await pool.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = $1",
        table_name,
    )
    return {row["column_name"] for row in rows}


class AirPostgres:
    """Asyncpg-backed persistence for AirModel classes."""

    def __init__(self) -> None:
        self.pool: Any | None = None

    def connect(self, pool: Any) -> None:
        """Attach a pool and make this the active AirModel backend."""
        self.pool = pool
        set_model_backend(self)

    def disconnect(self) -> None:
        """Detach the pool and unregister this backend if it is active."""
        self.pool = None
        clear_model_backend(self)

    def _executor(self) -> Any:
        connection = _current_connection.get()
        if connection is not None:
            return connection
        if self.pool is None:
            msg = "No database connection. Ensure AirPostgres.lifespan() is active."
            raise RuntimeError(msg)
        return self.pool

    def lifespan(self, url: str, **pool_kwargs: Any) -> Any:
        """Return an ASGI lifespan context manager that owns an asyncpg pool."""
        backend = self

        @asynccontextmanager
        async def _lifespan(app: Any) -> AsyncIterator[None]:
            import asyncpg  # noqa: PLC0415

            pool = await asyncpg.create_pool(url, **pool_kwargs)
            backend.connect(pool)
            try:
                yield
            finally:
                if backend.pool is not None:
                    await backend.pool.close()
                backend.disconnect()

        return _lifespan

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[None]:
        """Run AirModel operations in one PostgreSQL transaction."""
        if self.pool is None:
            msg = "No database connection. Ensure AirPostgres.lifespan() is active."
            raise RuntimeError(msg)

        async with self.pool.acquire() as connection:
            transaction = connection.transaction()
            await transaction.start()
            token = _current_connection.set(connection)
            try:
                yield
                await transaction.commit()
            except BaseException:
                await transaction.rollback()
                raise
            finally:
                _current_connection.reset(token)

    async def insert(self, model: type[AirModel], values: Mapping[str, Any]) -> Mapping[str, Any]:
        """Insert one row and return the stored record."""
        fields = list(values)
        table = model.database_table()
        if fields:
            columns = ", ".join(f'"{field}"' for field in fields)
            placeholders = ", ".join(f"${index}" for index in range(1, len(fields) + 1))
            sql = f'INSERT INTO "{table}" ({columns}) VALUES ({placeholders}) RETURNING *'
            row = await self._executor().fetchrow(sql, *(values[field] for field in fields))
        else:
            row = await self._executor().fetchrow(f'INSERT INTO "{table}" DEFAULT VALUES RETURNING *')
        return dict(row)

    async def insert_many(
        self,
        model: type[AirModel],
        values: Sequence[Mapping[str, Any]],
    ) -> Sequence[Mapping[str, Any]]:
        """Insert rows in one PostgreSQL statement and return their records."""
        if not values:
            return []
        fields = list(values[0])
        columns = ", ".join(f'"{field}"' for field in fields)
        groups: list[str] = []
        parameters: list[Any] = []
        for item_index, item in enumerate(values):
            start = item_index * len(fields) + 1
            groups.append("(" + ", ".join(f"${start + field_index}" for field_index in range(len(fields))) + ")")
            parameters.extend(item[field] for field in fields)
        sql = f'INSERT INTO "{model.database_table()}" ({columns}) VALUES {", ".join(groups)} RETURNING *'
        return [dict(row) for row in await self._executor().fetch(sql, *parameters)]

    async def select(self, query: Query) -> Sequence[Mapping[str, Any]]:
        """Return rows matching a backend-neutral AirModel query."""
        conditions, values = _where(query.predicates)
        sql = f'SELECT * FROM "{query.model.database_table()}"'
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        sql = _with_ordering_and_window(sql, query)
        return [dict(row) for row in await self._executor().fetch(sql, *values)]

    async def count(self, query: Query) -> int:
        """Return the number of rows matching a backend-neutral query."""
        conditions, values = _where(query.predicates)
        sql = f'SELECT COUNT(*) FROM "{query.model.database_table()}"'
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        return int(await self._executor().fetchval(sql, *values))

    async def update(
        self,
        model: type[AirModel],
        primary_key: Any,
        values: Mapping[str, Any],
    ) -> Mapping[str, Any]:
        """Update one row and return its stored record."""
        primary_key_field = model.primary_key_field()
        if primary_key_field is None:
            msg = f"{model.__name__} has no primary_key field"
            raise ValueError(msg)
        table = model.database_table()
        if not values:
            row = await self._executor().fetchrow(
                f'SELECT * FROM "{table}" WHERE "{primary_key_field}" = $1',
                primary_key,
            )
        else:
            assignments = ", ".join(f'"{field}" = ${index}' for index, field in enumerate(values, 1))
            sql = f'UPDATE "{table}" SET {assignments} WHERE "{primary_key_field}" = ${len(values) + 1} RETURNING *'
            row = await self._executor().fetchrow(sql, *values.values(), primary_key)
        if row is None:
            msg = "Cannot update a row that does not exist."
            raise ValueError(msg)
        return dict(row)

    async def update_many(self, query: Query, values: Mapping[str, Any]) -> int:
        """Update rows matching a backend-neutral query."""
        if not values:
            return 0
        assignments = ", ".join(f'"{field}" = ${index}' for index, field in enumerate(values, 1))
        conditions, where_values = _where(query.predicates, start_idx=len(values) + 1)
        sql = f'UPDATE "{query.model.database_table()}" SET {assignments}'
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        status = await self._executor().execute(sql, *values.values(), *where_values)
        return int(status.split()[-1])

    async def delete_many(self, query: Query) -> int:
        """Delete rows matching a backend-neutral query."""
        conditions, values = _where(query.predicates)
        sql = f'DELETE FROM "{query.model.database_table()}"'
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)
        status = await self._executor().execute(sql, *values)
        return int(status.split()[-1]) if isinstance(status, str) else 0

    async def create_tables(self, models: Iterable[type[AirModel]] | None = None) -> None:
        """Create and non-destructively add columns for model tables."""
        if self.pool is None:
            msg = "Database pool is not initialized. Did you forget to use AirPostgres.lifespan()?"
            raise RuntimeError(msg)

        for model in models or registered_models():
            await self.pool.execute(_create_table_sql(model))
            existing = await _get_existing_columns(self.pool, model.database_table())
            if not existing:
                continue
            primary_key = model.primary_key_field()
            for field_name in model.model_fields:
                if field_name != primary_key and field_name not in existing:
                    await self.pool.execute(_add_column_sql(model, field_name))


# AirDB was the original public name. Retain it for installed applications.
AirDB = AirPostgres
