import pytest
import app.database as db_module
from app.database import InMemoryLogDB


@pytest.fixture(autouse=True)
async def reset_db():
    """
    Replace the DB singleton with a fresh instance before every test.

    Why this is needed:
      - `aiorwlock.RWLock` binds itself to the asyncio event loop it is first
        used on. pytest-anyio creates a *new* event loop per test. If the same
        `db` object (and its RWLock) is reused across tests, the second test
        will crash with "bound to a different event loop".
      - Replacing the singleton also prevents data from one test leaking into
        another, keeping tests hermetic.
    """
    db_module.db = InMemoryLogDB()
    yield
    # Cleanup after the test as well (good habit, mirrors setup/teardown)
    db_module.db = InMemoryLogDB()
