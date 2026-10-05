"""Identity (website + Instagram, display and link forms) and the watermark built from it."""

from dataclasses import dataclass

from pics.hub.share import identity
from pics.hub.share.watermark import watermark


@dataclass
class Owner:
    website: str = ""
    instagram: str = ""


def test_display_forms_have_no_scheme_and_no_domain():
    a = identity.website("https://www.example.com/")
    assert (a.display, a.url) == ("example.com", "https://example.com")
    i = identity.instagram("https://instagram.com/you/")
    assert (i.display, i.url) == ("@you", "https://instagram.com/you")
    i = identity.instagram("@you")
    assert i.display == "@you"
    assert identity.website("") is None and identity.instagram("") is None


def test_each_event_chooses_its_lines():
    owner = Owner("example.com", "@you")
    assert identity.watermark_lines(owner, True, True) == ["example.com", "@you"]
    assert identity.watermark_lines(owner, True, False) == ["example.com"]
    assert identity.watermark_lines(owner, False, True) == ["@you"]
    assert identity.watermark_lines(owner, False, False) == []
    assert identity.watermark_lines(Owner(), True, True) == []  # nothing configured: no lines at all


def test_profile_pairs_each_identity_with_its_link():
    shown = identity.profile(Owner("www.example.com", "instagram.com/you"))
    assert shown["website"] == {"display": "example.com", "url": "https://example.com"}
    assert shown["instagram"] == {"display": "@you", "url": "https://instagram.com/you"}
    assert identity.profile(Owner()) == {"website": None, "instagram": None}


def test_two_lines_stack_and_only_real_lines_render():
    mark = watermark(("example.com", "@you"))
    assert mark.mode == "RGBA" and mark.height > watermark(("example.com",)).height
    assert watermark(("", "  ")) is None  # no real lines: nothing to render