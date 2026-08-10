# AirPostgres 0.2.0: PostgreSQL persistence for AirModel

AirPostgres 0.2.0 replaces the original package scaffold with a complete
asyncpg-backed persistence backend for Air 0.49 and later.

```bash
uv add "AirPostgres>=0.2.0"
```

## Added

- Asyncpg-backed CRUD, filtering, ordering, pagination, and bulk operations for
  `air.AirModel` classes.
- Pool lifecycle management, transactions, and non-destructive table creation.
- PostgreSQL mappings for strings, integers, floats, booleans, datetimes, and
  UUIDs.
- An `AirDB` compatibility alias for applications using the backend's original
  public name.

## Changed

- Replaced the generated command-line placeholder with the Air model backend.
- Raised the minimum supported Python version to 3.13.

## Upgrade notes

- AirPostgres requires Air 0.49 or later. Applications migrating from Air's
  former built-in PostgreSQL integration should create an `AirPostgres`
  instance explicitly and attach its lifespan to the application.
- Version 0.1.0 contained only the generated project scaffold. Version 0.2.0 is
  the first release that provides the backend described by the package name.
