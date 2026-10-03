# Storage

| copyparty volume | Holds | Service account | Why |
|---|---|---|---|
| `/photos` | One folder per event, files as named on the card | `rwm`, no delete | Without `d`, copyparty refuses deletes, renames instead of overwriting, and won't move onto an existing file. No bug in proofs can destroy a photo here. |
| `/photos-trash` | Culled files, same folder layout, prefixed with a file id | `rwmd` | The only place proofs may delete. Files reach it only through an apply you confirmed. |

`copyparty.py` also refuses `delete()` outside the trash volume, before copyparty would. These properties are tested against a real copyparty in `server/tests/test_copyparty_safety.py`.

## Import never leaves a broken file under a real name

An interrupted upload leaves a truncated file behind, and the service account can't delete it. So each file is uploaded to `/photos/_incoming/` under a unique name, its checksum is compared with the one copyparty reports, and only then is it moved to its real name. Junk from interrupted uploads can only collect in `_incoming/`; empty it from copyparty's own UI with your admin account. Importing the card again resumes unfinished uploads.

A file with the same name as one already there (a second camera, a wrapped file counter) is kept as `DSC_0005-<id>.JPG`.

## Duplicates

Every file's SHA-256 is recorded. Importing the same file again, into any event, is skipped. Files purged from the trash keep their record, so a re-imported card doesn't bring rejects back.

## Decisions and the trash

| Decision | Kept | To trash |
|---|---|---|
| Undecided | everything | nothing |
| Keep both | RAW + JPEG | nothing |
| JPEG only | JPEG | RAW (about 78% of the space, on a Nikon Z 30) |
| RAW only | RAW | JPEG |
| Reject | nothing | both |

Apply shows what it will move and refuses if anything changed since you looked. Changing a decision and applying again moves files back. Trashed files are deleted for good after `HUB_TRASH_DAYS` (default 14), or when you press Empty trash.

A "RAW only" photo is shared from the JPEG the camera embeds in the RAW. On a Nikon Z 30 that's full resolution (5568×3712) with the camera's look, but compressed much harder than a Fine JPEG: at 100% it keeps about 86% of the fine texture of the camera JPEG. At the 2400 px guests download, the difference doesn't show. It's a best-effort fallback, not a copy of the original JPEG.

## Backups


### Two T7s


## Why not S3

Garage (S3) on the NAS shares the same disk as copyparty, so it adds no space. S3 has no rename (a move is a copy plus a delete), and the no-delete model would have to be rebuilt with bucket policies. If photos ever move to cloud object storage, write an S3 version of the methods in `copyparty.py`; nothing else touches storage.
