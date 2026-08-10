# Unreleased

Record user-visible changes here before the next release.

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
