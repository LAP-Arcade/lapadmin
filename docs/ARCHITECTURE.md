## Quick picture

The app is a WSGI Flask Python app whose entrypoint is in `app/__init__.py`.

## Database

Database models are defined in `app/db`. Models are not strictly just their
database table, they can also define helpers, stringifications, etc.

All database interactions must be done via the ORM SQLAlchemy, no raw SQL. If
the SQL is not optimized, then write better SQLAlchemy code. Exceptions are
allowed for the migrations code.

Database migrations are handled via Alembic, and must be bi-directional.

## Routers

HTTP routes live under `app/routes`. A single file can hold multiple routes.
One file = One logic component, a concept. For example, `openings.py` holds
any route related to openings, there is no separate `visit.py` file for adding
or editing visits that are attached to an opening.

A route that is only meant to be called via the frontend JS must be prefixed
with `/api/`. A route that returns an HTML fragment must end with `/html`.

## Generic helpers

Lower-level features that read like "library components", are directly under
`app`. For example, `app/sumup.py` is the wrapper around the SumUp API.
"SumUp" is not a lapadmin feature, but some features need to call it.
