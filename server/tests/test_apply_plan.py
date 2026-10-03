from proofs.hub.apply.plan import make_plan
from proofs.hub.photos.models import Decision, FileState, Photo, PhotoFile

ROOT = "/photos"


def photo(decision, *files):
    p = Photo(decision=decision)
    p.files = [
        PhotoFile(
            id=i,
            kind=k,
            name=f"DSC_1.{k}",
            size=10,
            state=s,
            path=f"/photos/ev/DSC_1.{k}",
            trash_path=f"/photos/_trash/ev/{i}-DSC_1.{k}" if s == FileState.trashed else None,
        )
        for i, (k, s) in enumerate(files, start=len(files) * 10)
    ]
    return p


def moves(*photos):
    return sorted((m.name, m.to_trash) for m in make_plan(list(photos), ROOT).moves)


P, T, W = FileState.present, FileState.trashed, FileState.pending


def test_reject_trashes_both():
    assert moves(photo(Decision.reject, ("jpeg", P), ("raw", P))) == [("DSC_1.jpeg", True), ("DSC_1.raw", True)]


def test_keep_jpeg_trashes_only_raw():
    assert moves(photo(Decision.keep_jpeg, ("jpeg", P), ("raw", P))) == [("DSC_1.raw", True)]


def test_keep_and_undecided_touch_nothing():
    assert moves(photo(Decision.keep_raw, ("jpeg", P), ("raw", P)), photo(Decision.undecided, ("raw", P))) == []


def test_changing_your_mind_restores():
    assert moves(photo(Decision.keep_raw, ("jpeg", P), ("raw", T))) == [("DSC_1.raw", False)]


def test_never_strips_a_raw_only_photo_to_nothing():
    assert moves(photo(Decision.keep_jpeg, ("raw", P))) == []


def test_files_still_uploading_wait():
    plan = make_plan([photo(Decision.reject, ("jpeg", W), ("raw", P))], ROOT)
    assert (plan.waiting, [m.name for m in plan.moves]) == (1, ["DSC_1.raw"])


def test_trash_path_mirrors_folder_and_is_unique():
    plan = make_plan([photo(Decision.reject, ("raw", P))], ROOT)
    assert plan.moves[0].dest == "/photos/_trash/ev/10-DSC_1.raw"
