from threading import Lock
from time import monotonic
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError


class DatabaseReadiness:
    def __init__(self, database, logger, retry_after=15):
        self.database = database
        self.logger = logger
        self.retry_after = retry_after
        self._ready = False
        self._next_check = 0
        self._lock = Lock()

    def mark_unavailable(self):
        self._ready = False
        self._next_check = monotonic() + self.retry_after

    def available(self):
        if self._ready:
            return True
        if monotonic() < self._next_check or not self._lock.acquire(blocking=False):
            return False
        try:
            if self._ready:
                return True
            if monotonic() < self._next_check:
                return False
            self._next_check = monotonic() + self.retry_after
            try:
                schema = inspect(self.database.engine)
                for table in self.database.metadata.sorted_tables:
                    if not schema.has_table(table.name) or not set(table.columns.keys()).issubset(
                            {column["name"] for column in schema.get_columns(table.name)}):
                        self.logger.warning("Database schema is not ready. Apply the reviewed migrations; data services remain unavailable.")
                        return False
            except SQLAlchemyError:
                self.database.session.remove()
                self.logger.warning("Database is unreachable. The website remains available; data services will retry.")
                return False
            self._ready = True
            self.logger.info("Database schema is ready. Data services are available.")
            return True
        finally:
            self._lock.release()
