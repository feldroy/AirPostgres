# Usage

AirPostgres supplies PostgreSQL persistence while model definitions and public
CRUD methods stay in Air core:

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

Application models import only from `air`, so switching to another backend
does not require changing their definitions.
