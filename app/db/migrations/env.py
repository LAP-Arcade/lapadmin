from collections.abc import Iterable
from logging.config import fileConfig

import alembic.autogenerate.render
from alembic import context
from alembic.autogenerate import renderers
from alembic.environment import MigrationContext
from alembic.operations import MigrationScript, ops
from sqlalchemy import engine_from_config, pool

from app import db

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

config.set_main_option("sqlalchemy.url", db.URI)

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = db.Table.metadata


@renderers.dispatch_for(ops.ModifyTableOps, replace=True)
def render_modify_table(autogen_context, op: ops.ModifyTableOps) -> list[str]:
    """
    Batch operations rebuild SQLite tables from their reflection, which loses
    AUTOINCREMENT, so it has to be passed again, see Historized.
    """
    lines = alembic.autogenerate.render._render_modify_table(
        autogen_context, op
    )
    table = target_metadata.tables.get(op.table_name)
    if (
        lines
        and table is not None
        and table.dialect_options["sqlite"]["autoincrement"]
    ):
        lines[0] = lines[0].replace(
            ") as batch_op:",
            ', table_kwargs={"sqlite_autoincrement": True}) as batch_op:',
        )
    return lines

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    def process_revision_directives(
        context: MigrationContext,
        revision: str | Iterable[str | None] | Iterable[str],
        directives: list[MigrationScript],
    ):
        if not config.cmd_opts:
            return
        if getattr(config.cmd_opts, "autogenerate", False):
            script = directives[0]
            assert script.upgrade_ops is not None
            if script.upgrade_ops.is_empty():
                directives[:] = []

    def include_name(name, type_, parent_names):
        if name in ("sessions",):
            return False
        return True

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            process_revision_directives=process_revision_directives,
            include_name=include_name,
            render_as_batch=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
