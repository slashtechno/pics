"""What a visit says about the visitor, kept as coarse labels: a country, an operating system, a browser.

Nothing here keeps the address or the user-agent string. geo.py turns the address into a country and
ua-parser turns the user-agent into a family name ("iOS", "Instagram"); only those names are stored.
"""

from fastapi import Request
from ua_parser import parse

from pics.hub.stats import geo


def labels(request: Request) -> dict[str, str]:
    """`{kind: label}` for the stats rows of one visit. Anything that can't be told is left out."""
    found: dict[str, str] = {}
    # request.state.client_ip is the real address (hub/ratelimit.py decides which header to believe), so
    # a different proxy later changes that one place, not this module.
    if country := geo.country(request.state.client_ip):
        found["country"] = country
    agent = parse(request.headers.get("user-agent", ""))
    if agent.os and agent.os.family != "Other":
        found["os"] = agent.os.family
    if agent.user_agent and agent.user_agent.family != "Other":
        found["browser"] = agent.user_agent.family
    return found
