"""An event's link names: its address and aliases share one namespace."""

import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from pics.hub.events.models import Event, new_address

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _names_taken(db: Session, exclude: Event) -> set[str]:
    """Every address and alias every *other* event claims. One namespace, so a name can only belong to
    one event: a rename can't quietly steal another event's link, and an alias can't shadow one."""
    names = set()
    for other in db.scalars(select(Event)):
        names |= {other.address} | other.alias_set()
    return names - ({exclude.address} | exclude.alias_set())


def _typed(name: str, own: set[str]) -> str:
    """A name as the owner means it. One the event already answers to stays exactly as it is: a random address
    mixes cases and may hold characters a typed name can't."""
    name = name.strip()
    return name if name in own else name.lower()


def set_links(event: Event, db: Session, links: dict[str, str]) -> None:
    """Apply a typed `address` and/or `aliases`. One namespace: names the owner types must be
    link-shaped and free; every value the event answered to before keeps working, as an alias the owner
    can delete to revoke a link."""
    own = {event.address} | event.alias_set()
    typed_address = _typed(links.get("address") or "", own)
    typed_aliases = {_typed(a, own) for a in (links.get("aliases") or "").split(",") if a.strip()}
    for name in ({typed_address} | typed_aliases) - own - {""}:
        if not SLUG.fullmatch(name):
            raise HTTPException(422, f"'{name}' isn't a valid link: lowercase letters, digits, dashes")
    address = typed_address or (new_address() if "address" in links else event.address)
    aliases = typed_aliases if "aliases" in links else event.alias_set()
    clash = ({address} | aliases) & _names_taken(db, exclude=event)
    if clash:
        raise HTTPException(409, f"'{clash.pop()}' is already in use by another event")
    aliases -= {address}  # an alias promoted back to being the address is no longer an alias
    if event.address and address != event.address:
        aliases.add(event.address)  # not validated: whatever the address already was, random string included
    event.address, event.aliases = address, ",".join(sorted(aliases))
