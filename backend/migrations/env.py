from alembic import context

from app.database import engine
from app.song_repository import SongRecord


if context.is_offline_mode():
    context.configure(url=engine.url, literal_binds=True, target_metadata=SongRecord.metadata)
    with context.begin_transaction():
        context.run_migrations()
else:
    with (context.config.attributes.get("engine") or engine).connect() as connection:
        context.configure(connection=connection, target_metadata=SongRecord.metadata)
        with context.begin_transaction():
            context.run_migrations()
