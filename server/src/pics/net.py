import httpx


def first_reachable(urls: list[str], timeout: float = 2) -> str:
    """The first URL that answers at all, e.g. the direct cable before the LAN. The last one if none do,
    so the error the caller hits names a real address."""
    if not urls:
        raise ValueError("no URL given: the URL setting is empty or only whitespace")
    for url in urls:
        try:
            httpx.get(url, timeout=timeout)
            return url.rstrip("/")
        except httpx.TransportError:
            continue
    return urls[-1].rstrip("/")
