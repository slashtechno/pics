"""File operations (apply, empty trash, delete and restore gallery): one at a time, progress that outlives the tab."""

import threading
from contextlib import nullcontext

import pytest

from pics.hub.trash.ops import Busy, FileOps, Operation
from tests.helpers import register, store


def ops_in_a_thread() -> FileOps:
    return FileOps(lambda: nullcontext(None), background=True)  # the work under test never touches the database


def test_a_repeat_start_returns_the_running_operation_and_does_not_run_twice():
    ops, gate, runs = ops_in_a_thread(), threading.Event(), []

    def work(db, progress):
        runs.append(1)
        gate.wait(5)
        progress.tick()
        return {"n": 1}, []

    first = ops.start("apply", 1, 1, work)
    assert ops.start("apply", 1, 1, work) is first  # a double click, or a click after a reload
    gate.set()
    ops.wait()
    assert (len(runs), first.running, first.done, first.counts) == (1, False, 1, {"n": 1})


def test_a_different_operation_is_refused_while_one_runs_then_allowed():
    ops, gate = ops_in_a_thread(), threading.Event()
    ops.start("apply", 1, 0, lambda db, p: (gate.wait(5), ({}, []))[1])
    with pytest.raises(Busy):
        ops.start("empty_trash", None, 0, lambda db, p: ({}, []))
    with pytest.raises(Busy):
        ops.start("apply", 2, 0, lambda db, p: ({}, []))  # another event is still a file operation
    gate.set()
    ops.wait()
    again = ops.start("empty_trash", None, 0, lambda db, p: ({"deleted": 0}, []))
    ops.wait()
    assert again.id == 2 and ops.current() is again  # the finished one stays readable until the next starts


def test_a_crashed_operation_says_why_and_frees_the_slot():
    ops = ops_in_a_thread()

    def work(db, progress):
        raise RuntimeError("NAS unreachable")

    op = ops.start("apply", 1, 3, work)
    ops.wait()
    assert (op.running, op.failure) == (False, "NAS unreachable")
    ops.start("apply", 1, 3, lambda db, p: ({}, []))  # re-running is allowed


def test_the_web_reads_progress_and_the_finished_result_from_the_server(hub, event, storage, tmp_path):
    assert hub.get("/api/file-ops").json() is None
    pid = register(hub, event["id"], decision="keep_jpeg")
    store(hub, storage, tmp_path, event, pid)
    hub.post(f"/api/events/{event['id']}/apply", json={"trash_count": 1})
    op = hub.get("/api/file-ops").json()
    assert (op["kind"], op["event_id"], op["running"], op["done"], op["total"]) == ("apply", event["id"], False, 1, 1)
    assert op["counts"] == {"trashed": 1, "restored": 0}


def test_routes_refuse_while_busy_but_a_repeat_of_the_running_one_just_answers(hub, event):
    ops: FileOps = hub.app.state.file_ops
    ops._op = Operation(id=7, kind="apply", event_id=event["id"], total=10, done=4)  # an apply mid-run
    r = hub.post("/api/trash/empty", json={"file_count": 0})
    assert r.status_code == 409 and "still running" in r.json()["detail"]
    # The stale-plan check must not turn a double click into an error: the plan changed because it is running
    again = hub.post(f"/api/events/{event['id']}/apply", json={"trash_count": 999}).json()
    assert (again["id"], again["done"], again["total"], again["running"]) == (7, 4, 10, True)


def test_the_threaded_path_reports_the_same_result(hub, event, storage, tmp_path):
    """Every other route test runs the work inline; this one runs it on its own thread, as in production."""
    hub.app.state.file_ops = ops = FileOps(hub.app.state.sessions, background=True)
    pid = register(hub, event["id"], decision="keep_jpeg")
    store(hub, storage, tmp_path, event, pid)
    hub.post(f"/api/events/{event['id']}/apply", json={"trash_count": 1})
    ops.wait()
    op = hub.get("/api/file-ops").json()
    assert (op["running"], op["failure"], op["errors"], op["counts"]) == (False, None, [], {"trashed": 1, "restored": 0})


def test_emptying_the_trash_finishes_a_deleted_gallery_so_it_cannot_be_restored_empty(hub, event, storage, tmp_path):
    pid = register(hub, event["id"])
    store(hub, storage, tmp_path, event, pid)
    hub.delete(f"/api/events/{event['id']}", params={"confirmed": event["name"]})
    assert hub.post("/api/trash/empty", json={"file_count": 2}).json()["counts"] == {"deleted": 2}
    assert hub.get("/api/events", params={"include_deleted": True}).json() == []
    assert hub.post(f"/api/events/{event['id']}/restore").status_code == 404


def test_the_hourly_purge_waits_for_the_owners_operation_and_the_owner_for_the_purge():
    ops, gate = ops_in_a_thread(), threading.Event()
    ops.start("apply", 1, 0, lambda db, p: (gate.wait(5), ({}, []))[1])
    with ops.claim("The hourly trash cleanup") as free:
        assert not free  # a restore is mid-run: its files must not be deleted from under it
    gate.set()
    ops.wait()
    with ops.claim("The hourly trash cleanup") as free:
        assert free
        with pytest.raises(Busy, match="hourly trash cleanup"):
            ops.start("apply", 1, 0, lambda db, p: ({}, []))
    ops.start("apply", 1, 0, lambda db, p: ({}, []))  # the claim is released afterwards
