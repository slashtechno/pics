"""Sub-folders inside an event: where uploads land, and what names are refused."""

from pathlib import Path

import pytest

from pics.analysis.files import find_pairs
from pics.importer.pipeline import dest_dir, safe_dir


def make_card(tmp_path: Path) -> Path:
    dcim = tmp_path / "DCIM"
    a, b = dcim / "100NIKON", dcim / "101NIKON"
    a.mkdir(parents=True)
    b.mkdir()
    (a / "DSC_0001.JPG").write_bytes(b"a")
    (a / "DSC_0001.NEF").write_bytes(b"b")
    (b / "DSC_0001.JPG").write_bytes(b"c")  # same name, other folder: another photo
    hidden = dcim / ".hidden"
    hidden.mkdir(parents=True)
    (hidden / "DSC_0002.JPG").write_bytes(b"d")
    misc = dcim / "_MISC"
    misc.mkdir(parents=True)
    (misc / "shot.tif").write_bytes(b"e")
    return dcim


def test_pairs_group_per_folder_and_skip_hidden_folders(tmp_path):
    dcim = make_card(tmp_path)
    pairs = find_pairs(dcim)
    assert len(pairs) == 2  # same stem in two folders: two photos, never merged
    parents = sorted(p.jpeg.parent.name for p in pairs if p.jpeg)
    assert parents == ["100NIKON", "101NIKON"]  # hidden folders contribute nothing


def test_the_same_name_in_two_folders_never_collides_on_the_nas(tmp_path):
    dcim = make_card(tmp_path)
    a_dir = dest_dir("/photos/Ev", "", dcim, dcim / "100NIKON" / "DSC_0001.JPG", mirror=True)
    b_dir = dest_dir("/photos/Ev", "", dcim, dcim / "101NIKON" / "DSC_0001.JPG", mirror=True)
    assert a_dir != b_dir and "100NIKON" in a_dir
    assert dest_dir("/photos/Ev", "", dcim, dcim / "DSC_0009.JPG", mirror=True) == "/photos/Ev"


def test_subfolder_and_mirror_compose():
    card = Path("/card/DCIM")
    assert dest_dir("/photos/Ev", "day one", card, card / "100NIKON/DSC_0001.JPG", mirror=True) == "/photos/Ev/day one/100NIKON"
    assert dest_dir("/photos/Ev", "day one", card, card / "100NIKON/DSC_0001.JPG", mirror=False) == "/photos/Ev/day one"
    assert dest_dir("/photos/Ev", "", card, card / "DSC_0009.JPG", mirror=False) == "/photos/Ev"


@pytest.mark.parametrize(
    "sub",
    ["..", "a/../b", ".hidden", "_incoming", "."],
)
def test_typed_subfolders_refused(sub):
    with pytest.raises(ValueError):
        safe_dir(sub)


@pytest.mark.parametrize("sub", ["", " ", "day one", "a/b", "/", "a/"])
def test_typed_subfolders_that_are_fine(sub):
    assert safe_dir(sub) == sub.strip("/ ")


def test_mirror_refuses_hidden_or_system_card_folders(tmp_path):
    for name in ("_TRASH", ".stfolder", ".."):
        with pytest.raises(ValueError):
            dest_dir("/photos/Ev", "", tmp_path, tmp_path / name / "x.JPG", mirror=True)


def test_safe_dir_refuses_traversal_and_system_names():
    for bad in ("..", "a/../b", ".hidden", "_incoming", "."):
        with pytest.raises(ValueError):
            safe_dir(bad)