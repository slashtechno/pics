"""How a route starts a file operation and what it answers: the running (or finished) operation's state."""

from collections.abc import Callable

from fastapi import HTTPException
from pydantic import BaseModel

from pics.hub.trash.ops import Busy, FileOps, Kind, Operation, Work


class OperationOut(BaseModel):
    id: int  # a new one per started operation, so the web can tell "the one I started" from an old result
    kind: Kind
    event_id: int | None
    running: bool
    done: int  # files handled so far, of `total`
    total: int
    counts: dict[str, int]  # what the operation did; the keys depend on `kind`
    errors: list[str]  # files that couldn't be handled; re-running retries them
    failure: str | None  # the whole operation stopped early; re-running picks up where it left off


def operation_out(op: Operation) -> OperationOut:
    return OperationOut(**vars(op))


def launch(ops: FileOps, kind: Kind, event_id: int | None, prepare: Callable[[], tuple[int, Work]]) -> OperationOut:
    """Start the operation `prepare` describes (its file count and its work), after the route's own checks.
    If the same operation is already running, answer with it and skip `prepare`: a double click, or a click
    after a reload, must not fail on checks that the running operation itself made out of date."""
    if running := ops.running_same(kind, event_id):
        return operation_out(running)
    total, work = prepare()
    try:
        return operation_out(ops.start(kind, event_id, total, work))
    except Busy as e:
        raise HTTPException(409, str(e)) from None
