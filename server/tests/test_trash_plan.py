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
            path=f"ev/DSC_1.{k}",
            trash_path=f"ev/{i}-DSC_1.{k}" if s == T else None,
        )
        for i, (k, s) in enumerate(files, start=10)
    ]
    return p


def moves(*photos):
    return sorted((m.name, m.to_trash) for m in make_plan(list(photos)).moves)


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
    plan = make_plan([photo(Decision.reject, ("jpeg", W), ("raw", P))])
    assert (plan.waiting, [m.name for m in plan.moves]) == (1, ["DSC_1.raw"])


def test_trash_path_mirrors_the_folder_and_is_unique():
    plan = make_plan([photo(Decision.reject, ("raw", P))])
    assert plan.moves[0].dest == "ev/10-DSC_1.raw"


def test_a_decision_that_keeps_a_still_uploading_file_holds_the_photo():
    # "RAW only" while the RAW is uploading: the present JPEG must NOT be trashed yet
    plan = make_plan([photo(Decision.keep_raw, ("jpeg", P), ("raw", W))])
    assert (plan.waiting, plan.moves) == (1, [])
    # "JPEG only" while the JPEG is uploading: same hold
    plan = make_plan([photo(Decision.keep_jpeg, ("jpeg", W), ("raw", P))])
    assert (plan.waiting, plan.moves) == (1, [])



def test_keep_all_restores_whatever_files_the_photo_has_even_when_it_only_ever_had_one():
    """The web's Restore button sets keep_both, which must not assume a RAW+JPEG pair."""
    assert moves(photo(Decision.keep_both, ("jpeg", T))) == [("DSC_1.jpeg", False)]
    assert moves(photo(Decision.keep_both, ("raw", T))) == [("DSC_1.raw", False)]
    assert moves(photo(Decision.keep_both, ("jpeg", T), ("raw", D))) == [("DSC_1.jpeg", False)]  # a purged RAW stays gone
