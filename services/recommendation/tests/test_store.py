"""Saving priorities in a real PostgreSQL. Skipped when it isn't running."""
import asyncio
import os

import psycopg
import pytest

from services.recommendation import store

URL = os.environ.get("TEST_RECOMMENDATION_DATABASE_URL", "postgresql://recommendation:local-only@127.0.0.1:5433/saafroute")
RANKING = ("air", "safety", "noise", "time")


def link():
    try:
        return psycopg.connect(URL, connect_timeout=3)
    except psycopg.OperationalError:
        if "TEST_RECOMMENDATION_DATABASE_URL" in os.environ:        # CI must never skip this by accident
            raise
        pytest.skip("PostgreSQL isn't running, or was set up before Phase 3")


def test_this_service_cannot_open_another_services_tables():
    with link() as db, pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("CREATE TABLE public.x (a int)")
    with link() as db:
        if db.execute("SELECT 1 FROM pg_namespace WHERE nspname = 'environment'").fetchone():
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.execute("SELECT 1 FROM environment.air_readings")


def test_priorities_are_saved_per_person():
    link().close()

    async def run():
        saved = store.Preferences(URL)
        await saved.open()
        try:
            await saved.save("test-one", RANKING, 0.1)
            await saved.save("test-one", RANKING, 0.2)              # saving again replaces it
            assert await saved.get("test-one") == (RANKING, 0.2)
            assert await saved.get("test-two") is None
            with pytest.raises(psycopg.errors.CheckViolation):
                await saved.save("test-one", ("time",) * 4, 0.2)    # the database checks too
        finally:
            await saved._run("DELETE FROM preferences WHERE user_id = 'test-one' RETURNING user_id", ())
            await saved.close()
    asyncio.run(run())
