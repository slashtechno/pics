import socket

import httpx


class Unreachable(Exception):
    """None of the URLs answered. The text lists each one with why, e.g. "http://a:3923 (name does not resolve)"."""


def _why(e: httpx.TransportError) -> str:
    if isinstance(e, httpx.TimeoutException):
        return "timed out"
    cause = e
    while cause is not None:  # httpx wraps the socket error; look through the chain for the real reason
        if isinstance(cause, socket.gaierror):
            return "name does not resolve"
        if isinstance(cause, ConnectionRefusedError):
            return "connection refused"
        cause = cause.__cause__ or cause.__context__
    return str(e) or type(e).__name__


def first_reachable(urls: list[str], timeout: float = 2, strict: bool = False) -> str:
    """The first URL that answers at all, e.g. the direct cable before the LAN. If none do: the last one, so
    the error the caller hits names a real address (a hub must still start with the NAS down), or with
    `strict` raise Unreachable naming every URL tried (an import should stop once, up front)."""
    if not urls:
        raise ValueError("no URL given: the URL setting is empty or only whitespace")
    failed = []
    for url in urls:
        try:
            httpx.get(url, timeout=timeout)
            return url.rstrip("/")
        except httpx.TransportError as e:
            failed.append(f"{url.rstrip('/')} ({_why(e)})")
    if strict:
        raise Unreachable(", ".join(failed))
    return urls[-1].rstrip("/")
