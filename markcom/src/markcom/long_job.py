import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from nicegui import run

logger: logging.Logger = logging.getLogger(__name__)

NO_PROGRESS: float = 0.0


class JobRunningError(RuntimeError): ...


class LongJob:
    """Runs on a worker thread. Pages poll its attributes, so it never touches their elements."""

    def __init__(self, work: Callable[["LongJob"], None]) -> None:
        self._work: Callable[[LongJob], None] = work
        self.fraction: float = NO_PROGRESS
        self.failures: tuple[str, ...] = ()
        self.is_running: bool = False

    def report_progress(self, fraction: float) -> None:
        self.fraction = fraction

    def report_failure(self, failure: str) -> None:
        logger.warning("part of the job failed: %s", failure)
        self.failures += (failure,)

    async def run(self) -> None:
        with self._running():
            await run.io_bound(self._work, self)

    @contextmanager
    def _running(self) -> Iterator[None]:
        if self.is_running:
            raise JobRunningError
        self.fraction = NO_PROGRESS
        self.failures = ()
        self.is_running = True
        logger.info("job started")
        try:
            yield
        except Exception as error:
            logger.exception("job failed")
            self.failures += (str(error) or type(error).__name__,)
        finally:
            self.is_running = False
            logger.info("job ended, fraction done %.2f", self.fraction)
