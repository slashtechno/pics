"""The watermark built from the owner's profile links."""

from pics.hub.share.watermark import watermark


def test_two_lines_stack_and_only_real_lines_render():
    mark = watermark(("example.com", "@you"))
    assert mark.mode == "RGBA" and mark.height > watermark(("example.com",)).height
    assert watermark(("", "  ")) is None  # no real lines: nothing to render
