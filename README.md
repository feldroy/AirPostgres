# AirPostgres

[![PyPI version](https://img.shields.io/pypi/v/AirPostgres.svg)](https://pypi.org/project/AirPostgres/)
[![PyPI downloads](https://static.pepy.tech/badge/AirPostgres/month)](https://pepy.tech/projects/AirPostgres)

PostgreSQL persistence for [`air.AirModel`](https://github.com/feldroy/air).

Air keeps model definitions and the async CRUD API in core. AirPostgres
provides the PostgreSQL-specific pieces: asyncpg pooling, SQL generation,
transactions, and table creation.

* [GitHub](https://github.com/feldroy/AirPostgres/) | [PyPI](https://pypi.org/project/AirPostgres/) | [Documentation](https://feldroy.github.io/AirPostgres/)
* Created by [Audrey M. Roy Greenfeld](https://audrey.feldroy.com/) and Daniel Roy Greenfeld | GitHub [@audreyfeldroy](https://github.com/audreyfeldroy) | PyPI [@audreyfeldroy](https://pypi.org/user/audreyfeldroy/)
* MIT License

## Features

* Async CRUD and backend-neutral query lookups for `AirModel` classes
* Asyncpg pool lifecycle and transaction management
* Idempotent table creation with non-destructive column additions
* Typed support for Python 3.13 and newer

## Installation

```bash
uv add AirPostgres
```

## Usage

```python
from contextlib import asynccontextmanager

import air
from airpostgres import AirPostgres


class Note(air.AirModel):
    id: int | None = air.AirField(default=None, primary_key=True)
    body: str


database = AirPostgres()


@asynccontextmanager
async def lifespan(app):
    async with database.lifespan("postgresql://localhost/example")(app):
        await database.create_tables()
        yield


app = air.Air(lifespan=lifespan)
```

Application models import only from `air`. Replacing AirPostgres with another
backend, such as AirD1, does not change those model definitions.

## Documentation

Full documentation is available on
[GitHub Pages](https://feldroy.github.io/AirPostgres/).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, testing, and
documentation instructions.

## Author

AirPostgres was created in 2026 by Audrey M. Roy Greenfeld and Daniel Roy Greenfeld.

Built with [Cookiecutter](https://github.com/cookiecutter/cookiecutter) and the [audreyfeldroy/cookiecutter-pypackage](https://github.com/audreyfeldroy/cookiecutter-pypackage) project template.
