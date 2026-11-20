"""One owner-started file operation at a time, whose progress outlives the browser tab.

Apply, empty trash, delete gallery and restore gallery all move or delete many files on the NAS, which
can take minutes. Each runs on a background thread here, and the web reads `current()` to show a progress
bar, so closing or reloading the tab loses nothing. The work itself is already safe to re-run after a
crash (`moves.py`, `purge.py`); this only makes the request side match. See docs/storage.md.

State is in memory on purpose: after a hub restart the plan or the trash listing re-derives what is
left, so there is nothing worth persisting. All of them share one slot, because emptying the trash
while an apply restores from it could delete a photo the owner just asked to bring back. The hourly
purge takes the same slot (`claim`) for the same reason: it would otherwise delete a file the moment
after a restore put it back.
"""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.orm import Session, sessionmaker

log = logging.getLogger(__name__)

Kind = Literal["apply", "empty_trash", "delete_event", "restore_event"]


class Busy(Exception):
    """The slot is taken; the message says by what, for the owner to read."""


@dataclass
class Operation:
    id: int
    kind: Kind
    event_id: int | None
    total: int
    done: int = 0
    running: bool = True
    counts: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    failure: str | None = None  # the work itself crashed, e.g. the NAS is unreachable


class Progress:
    """What a work function calls once per file, so the bar moves."""

    def __init__(self, op: Operation):
        self._op = op

    def tick(self) -> None:
        self._op.done += 1


# Gets its own database session (the request's is closed by the time it runs); returns counts and errors.
Work = Callable[[Session, Progress], tuple[dict[str, int], list[str]]]


class FileOps:
    def __init__(self, sessions: sessionmaker, *, background: bool = True):
        self._sessions = sessions
        self._background = background  # False: run in the caller, so tests see a finished operation
        self._lock = threading.Lock()
        self._op: Operation | None = None  # the running one, else the last one to finish
        self._thread: threading.Thread | None = None
        self._claimed_by: str | None = None  # a job without an Operation of its own (the hourly purge)
        self._next_id = 1

    def current(self) -> Operation | None:
        return self._op

    def running_same(self, kind: Kind, event_id: int | None) -> Operation | None:
        op = self._op
        return op if op and op.running and (op.kind, op.event_id) == (kind, event_id) else None

    @contextmanager
    def claim(self, what: str) -> Iterator[bool]:
        """Hold the slot for work that has no progress to show. Yields False, and holds nothing, if the slot is taken."""
        with self._lock:
            free = not (self._op and self._op.running) and self._claimed_by is None
            if free:
                self._claimed_by = what
        try:
            yield free
        finally:
            if free:
                self._claimed_by = None

    def start(self, kind: Kind, event_id: int | None, total: int, work: Work) -> Operation:
        """Start `work`, or return the operation already doing the same job. Raises `Busy` if the slot is taken by anything else."""
        with self._lock:
            if self._claimed_by:
                raise Busy(f"{self._claimed_by} is running. Try again in a minute.")
            op = self._op
            if op and op.running:
                if (op.kind, op.event_id) == (kind, event_id):
                    return op
                raise Busy("Another file operation is still running. Wait for it to finish.")
            op = self._op = Operation(self._next_id, kind, event_id, total)
            self._next_id += 1
        if self._background:
            self._thread = threading.Thread(target=self._run, args=(op, work), daemon=True)
            self._thread.start()
        else:
            self._run(op, work)
        return op

    def wait(self) -> None:
        """For tests: block until the running operation ends."""
        if self._thread:
            self._thread.join()

    def _run(self, op: Operation, work: Work) -> None:
        try:
            with self._sessions() as db:
                op.counts, op.errors = work(db, Progress(op))
        except Exception as e:  # shown to the owner; the plan or trash listing shows what is left to re-run
            log.exception("%s failed", op.kind)
            op.failure = str(e) or type(e).__name__
        finally:
            op.running = False
