from pics.hub.photos.models import Decision, FileState, Photo, PhotoFile
from pics.hub.trash.plan import make_plan

P, T, W, D = FileState.present, FileState.trashed, FileState.pending, FileState.deleted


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
            trash_path=f"/photos-trash/ev/{i}-DSC_1.{k}" if s == T else None,
        )
        for i, (k, s) in enumerate(files, start=10)
    ]
    return p


def moves(*photos):
    return sorted((m.name, m.to_trash) for m in make_plan(list(photos), "/photos", "/photos-trash").moves)


def test_each_decision_drops_the_right_files():
    both = (("jpeg", P), ("raw", P))
    assert moves(photo(Decision.keep_both, *both)) == []
    assert moves(photo(Decision.undecided, *both)) == []
    assert moves(photo(Decision.keep_jpeg, *both)) == [("DSC_1.raw", True)]
    assert moves(photo(Decision.keep_raw, *both)) == [("DSC_1.jpeg", True)]
    assert moves(photo(Decision.reject, *both)) == [("DSC_1.jpeg", True), ("DSC_1.raw", True)]


def test_changing_your_mind_restores():
    assert moves(photo(Decision.keep_both, ("jpeg", P), ("raw", T))) == [("DSC_1.raw", False)]


def test_never_strips_a_kept_photo_of_its_last_file():
    assert moves(photo(Decision.keep_jpeg, ("raw", P))) == []
    assert moves(photo(Decision.keep_raw, ("jpeg", P))) == []
    assert moves(photo(Decision.keep_jpeg, ("jpeg", D), ("raw", P))) == []  # JPEG already purged


def test_files_still_uploading_wait():
    plan = make_plan([photo(Decision.reject, ("jpeg", W), ("raw", P))], "/photos", "/photos-trash")
    assert (plan.waiting, [m.name for m in plan.moves]) == (1, ["DSC_1.raw"])


def test_trash_path_is_in_the_trash_volume_and_unique():
    plan = make_plan([photo(Decision.reject, ("raw", P))], "/photos", "/photos-trash")
    assert plan.moves[0].dest == "/photos-trash/ev/10-DSC_1.raw"


def test_a_decision_that_keeps_a_still_uploading_file_holds_the_photo():
    # "RAW only" while the RAW is uploading: the present JPEG must NOT be trashed yet
    plan = make_plan([photo(Decision.keep_raw, ("jpeg", P), ("raw", W))], "/photos", "/photos-trash")
    assert (plan.waiting, plan.moves) == (1, [])
    # "JPEG only" while the JPEG is uploading: same hold
    plan = make_plan([photo(Decision.keep_jpeg, ("jpeg", W), ("raw", P))], "/photos", "/photos-trash")
    assert (plan.waiting, plan.moves) == (1, [])
    # a pending file the decision DROPS is merely waiting, as before
    plan = make_plan([photo(Decision.reject, ("jpeg", W), ("raw", P))], "/photos", "/photos-trash")
    assert (plan.waiting, [m.name for m in plan.moves]) == (1, ["DSC_1.raw"])
