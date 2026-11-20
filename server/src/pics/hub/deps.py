"""FastAPI dependencies shared by hub features. Everything lives on app.state, set in app.py."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session, sessionmaker

from pics.config import HubSettings
from pics.hub.photos.reconcile import PreviewSweeper
from pics.hub.previews import Previews
from pics.hub.security.log import SecurityLog
from pics.hub.stats.log import Stats
from pics.hub.trash.ops import FileOps
from pics.storage import Storage


def get_settings(request: Request) -> HubSettings:
    return request.app.state.settings


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


def get_previews(request: Request) -> Previews:
    return request.app.state.previews


def get_sweeper(request: Request) -> PreviewSweeper:
    return request.app.state.sweeper


def get_file_ops(request: Request) -> FileOps:
    return request.app.state.file_ops


def get_security_log(request: Request) -> SecurityLog:
    return request.app.state.security


def get_stats(request: Request) -> Stats:
    return request.app.state.stats


def get_db(request: Request) -> Iterator[Session]:
    factory: sessionmaker = request.app.state.sessions
    with factory() as session:
        yield session
