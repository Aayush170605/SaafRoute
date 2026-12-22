"""Saves each person's priorities in PostgreSQL."""
from pathlib import Path

from psycopg_pool import AsyncConnectionPool

SCHEMA = Path(__file__).with_name("schema.sql")


class NotSetUp(Exception):
    """There is no database, as on a laptop without Docker."""


class Preferences:
    def __init__(self, url):
        self.pool = AsyncConnectionPool(url, min_size=1, max_size=5, timeout=3, open=False, kwargs={
            "connect_timeout": 3, "options": "-c search_path=recommendation"}) if url else None
        self.ready = False

    async def open(self):
        if self.pool:
            await self.pool.open()          # doesn't wait, so the service starts even if the database is down

    async def close(self):
        if self.pool:
            await self.pool.close()

    async def _run(self, query, values):
        if self.pool is None:
            raise NotSetUp
        async with self.pool.connection() as link:
            if not self.ready:
                await link.execute("SELECT pg_advisory_xact_lock(7100)")    # copies that start together take turns
                await link.execute(SCHEMA.read_text())
                await link.commit()
                self.ready = True
            return await (await link.execute(query, values)).fetchone()

    async def get(self, user):
        """-> (ranking, limit), or None if this person hasn't saved any."""
        row = await self._run("SELECT ranking, time_limit FROM preferences WHERE user_id = %s", (user,))
        return (tuple(row[0]), round(row[1], 2)) if row else None

    async def save(self, user, ranking, limit):
        await self._run("""INSERT INTO preferences (user_id, ranking, time_limit) VALUES (%s, %s, %s)
                           ON CONFLICT (user_id) DO UPDATE SET ranking = excluded.ranking, time_limit = excluded.time_limit, updated_at = now()
                           RETURNING user_id""", (user, list(ranking), limit))
