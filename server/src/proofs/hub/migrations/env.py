from alembic import context

import proofs.hub.models  # noqa: F401  registers every table on Base.metadata
from proofs.hub.db import Base

# render_as_batch: SQLite can't ALTER most column changes, so Alembic rebuilds the table
with context.config.attributes["engine"].connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
