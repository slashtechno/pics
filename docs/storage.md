# Storage

| copyparty volume | Holds | Service account | Why |
|---|---|---|---|
| `/photos` | One folder per event, files as named at the source | `rwm`, no delete | Without `d`, copyparty refuses deletes, renames instead of overwriting, and won't move onto an existing file. No bug in pics can destroy a photo here. |
| `/photos-trash` | Culled files, same folder layout, prefixed with a file id | `rwmd` | The only place pics may delete. Files reach it only through an owner-confirmed action: an apply, or deleting a gallery. |


## Why copyparty, and where the volumes live

Copyparty is the upload door because the no-delete account is enforced by a different process than pics, so a bug in pics can't bypass it, and the NAS already runs it. Resumable upload isn't part of the reason: the backend does one whole-file `PUT`, and the importer retries a failed file. Replacing it means moving that rule to something else pics can't reach (a read-only mount plus a commit step under another user), which is more to run than copyparty. The options and library checks are recorded in [dumps/2026-11-10-copyparty-alternatives.md](dumps/2026-11-10-copyparty-alternatives.md), for reference only.

The volumes can sit on any drive ([deploy.md](deploy.md#renaming-a-volume)). Keep photos and trash on the same filesystem so a cull is a rename. Across filesystems copyparty copies instead, which works; if the disk fills partway, a truncated copy left in the trash is removed, and for a restore into photos the error names the file to delete in copyparty ([details](dumps/2026-11-10-storage-plan.md#verification-against-a-real-copyparty)).

## Where storage code lives

Nothing outside `server/src/pics/storage/` talks to a backend. Everything else uses the `Storage` interface from `storage/base.py`, built by `open_storage()` in `storage/__init__.py`.

| File | Job |
|---|---|
| `storage/base.py` | The interface, the typed listing entry, the one error type (`StorageError`), `join()`, and the rules every backend shares: the delete guard, `exists`, `read`, `stored_checksum`, `stored_path` |
| `storage/copyparty.py` | The copyparty backend |

A backend is handed full paths like `/photos/<event>/<file>`, but the database stores them relative to the volume (`<event>/<file>`); `Storage.at`, `at_trash` and `relative` are the only places the volume name is added or removed. So a new backend maps paths to its own keys, and renaming a volume changes configuration, never data.

## Import never leaves a broken file under a real name

An interrupted upload leaves a truncated file behind, and the service account can't delete it. So each file is uploaded to `/photos/_incoming/` under a unique name, its checksum is compared with the one copyparty reports, and only then is it moved to its real name. Junk from interrupted uploads can only collect in `_incoming/`: the hourly purger (when the purge is on) moves it to `/photos-trash/_incoming/` once it's older than a day (a finished upload never waits in there that long) and deletes it after the trash's own grace period.

A file with the same name as one already there (a second camera, a wrapped file counter) is kept as `DSC_0005-<id>.JPG`.

## Files still uploading

A photo's files are registered before they're uploaded, so a file the hub knows but the NAS doesn't hold yet is `pending`. Decisions don't touch pending files: applying a cull just reports how many are still waiting, and a decision that *keeps* a still-uploading file holds that photo's other files too — nothing is trashed until what the decision keeps is actually on the NAS. Once an upload lands, the next apply carries the decision out.

If an import was stopped or crashed and won't be resumed: the import page's next run of the same folder resumes the upload by itself (it skips whatever is already there). To drop the unfinished uploads instead, the event's "Apply decisions" sheet has **Forget the unfinished uploads** — the sheet first checks the NAS and says what will happen, and the button only confirms that forecast (the hub refuses with a conflict if the NAS or the event changed since, and the sheet re-checks). Files that did reach the NAS are kept; two rows that match one NAS file (same name and size) share it, only the first keeps it. A photo whose decision keeps a file that never arrived goes back to undecided (the sheet names them), or Apply would skip it for good. A photo left with no file at all goes, with an event left empty, and a picked cover that went with it is cleared. The folder copy of a file whose hub row was dropped mid-upload is the one case the importer can't clean up; it names the path to delete by hand in copyparty.

A deleted gallery waits in the trash like everything else: restore it from the events page until the trash empties. If some files could not move, the gallery stays visible and the result says how many are left; deleting again carries on, and every run restarts the grace of the files already trashed, so the hourly purge cannot take part of a gallery that is still on show.

## Duplicates

Every file's SHA-256 is recorded. Importing the same file again, into any event, is skipped. When the last file of a photo is purged from the trash, the photo goes (its faces, numbers, previews, counters and any cover pick with it) and only the hashes stay (`purged_files`), so re-importing the same card doesn't bring rejects back. The import page's **Also import files I deleted before** switch (`reimport` in the API) brings them back as new photos; a purged file of a photo that still has other files returns to that photo, and if the photo had chosen to keep only the other kind it goes back to undecided, or the next apply would trash the file again. A live file is never imported twice, switch or not. A purge that is cut short is finished by the next one (`retire_purged_photos`), and the hourly pass removes preview folders whose photo is gone (`Previews.sweep_orphans`, which leaves any touched in the last hour alone).

## Decisions and the trash

| Decision | Kept | To trash |
|---|---|---|
| Undecided | everything | nothing |
| Keep all | every file (RAW + JPEG, or the one it has) | nothing |
| JPEG only | JPEG | RAW (about 78% of the space, on a Nikon Z 30) |
| RAW only | RAW | JPEG |
| Reject | nothing | every file |

Apply shows what it will move and refuses if anything changed since you looked (the plan's `token` names the exact files, not just the counts). Apply, Empty trash, and deleting or restoring a gallery run in the background, one at a time (`hub/trash/ops.py`): the page shows a progress bar and keeps it across a close or reload, because the hub, not the tab, holds the state (in memory: after a hub restart the plan or the trash shows what is left, and running it again carries on). Starting the same operation twice answers with the one already running; starting a different one is refused until it ends, since emptying the trash while an apply restores from it could delete a photo you just asked back. The hourly purge takes the same slot (`FileOps.claim`) and skips its pass when it is taken. Changing a decision and applying again moves files back; the Apply decisions panel lists the photos coming back (`restoring` in the plan) and each has Leave in trash, which sets the decision that matches what is on the NAS so applying moves nothing. A photo with nothing left on the NAS (`in_trash`, `hub/trash/plan.py`) is frozen and left out of the event's figures, which count only photos with a file on the NAS and say how many are in the trash. The hub refuses every edit to it except Keep all (the restore) and Reject (changing your mind before you apply); the decision bar offers just **Restore** and **Leave in trash**, found under the **In trash** filter, where a picked set (or **Bulk actions**) restores many at once and touches only the photos with a file in the trash. Keep all works the same for a RAW+JPEG pair and for a photo that only ever had one file, so every file it still has returns on the next apply. A photo with one file still on the NAS (say JPEG only) is not frozen: changing its decision and applying brings the other file back. Undo history is dropped when an apply finishes. Rejecting always unshares, so a rejected photo comes back private. Trashed files are deleted for good after `HUB_TRASH_DAYS` (default 14) or the value set on the Settings page, or when you press Empty trash.

The one rule for which file a photo is seen through is `choose_source` in `analysis/preview.py`: the camera JPEG, else the JPEG embedded in the RAW. The cull grid, the loupe (fitted and zoomed), export, share downloads and re-analysis all follow it, and the loupe badge names the file. The hub stamps each photo's thumb and large preview with the file they were cut from (a `source` file beside them). A re-cut removes the stamp first and writes it last, each file flushed to disk before the next so a power cut can't leave a stamp over lost bytes, and so a request in the middle sees revision `0` (never cached for good) and a missing file answers 404 instead of an error, and the revision always moves forward even on a filesystem with coarse timestamps. A sweep (`hub/photos/reconcile.py`) re-cuts any photo whose best file has changed, such as after a trash or restore or a JPEG arriving late; it runs at hub startup and after those events, one photo every half second, so the first start after upgrading re-cuts every unstamped preview from the NAS. Previews are caches, safe to delete. The photo list carries a `preview_rev` that changes on every re-cut, and the web puts it in the image URLs (`?v=`): a URL with the current revision is cached for good, any other is checked each time. The web learns a new revision the next time it reloads the photo list, so a trash or restore shows the new picture and badge on the next refresh after the sweep. Guest thumbnails and views have no revision in their URLs and are cached for an hour.

A "RAW only" photo is shared from the JPEG the camera embeds in the RAW. On a Nikon Z 30 that's full resolution (5568×3712) with the camera's look, but compressed much harder than a Fine JPEG: at 100% it keeps about 86% of the fine texture of the camera JPEG. At the 2400 px guests download, the difference doesn't show. It's a best-effort fallback, not a copy of the original JPEG.

## Safe to re-run

| If this stops halfway | Running it again |
|---|---|
| Import (interrupted: card pulled, drive unplugged, hub or wifi down) | Skips files already registered, finishes unfinished uploads, and recognises a file that was stored but never reported, so it isn't uploaded twice |
| Apply | Moves what's left; a move that already happened before a crash is recorded, not retried |
| Empty trash or the trash purge | Deletes what's left; a file already gone counts as deleted |
| The `_incoming` junk sweep | A file already moved is not seen again; a second junk file with the same name lands beside the first under a numbered suffix, and both age out on the trash volume |
| Database snapshot | Writes under a temporary name and checks it (SQLite integrity check, and it must hold tables) before keeping it; today's file is written again if it is empty or damaged |

## Backups



## Adding a backend

1. Add `storage/<name>.py` with a subclass of `Storage` and implement the abstract methods: `new_checksum`, `list_files`, `walk`, `can_list`, `upload`, `stream`, `move`, `_delete`. The method docstrings in `storage/base.py` say what each must do.
2. Return it from `open_storage()` (the one place a backend is chosen).
3. Add a factory for it to `BACKENDS` in `server/tests/test_storage_contract.py` and make every test there pass. Those tests are the guarantees below, so a backend that passes them is safe to run.
4. Add its settings to `config.py`, then run `uv run pics gen`.

What a backend must guarantee, each checked by the contract tests:

| Guarantee | Why it matters |
|---|---|
| `upload` never overwrites; a taken name gets a different path | A re-import can't replace an original |
| `move` onto an existing file fails and changes nothing | Apply and restore can't clobber a file |
| Nothing outside the trash volume can be deleted | A bug can't destroy a photo |
| A missing folder lists as empty | Folders appear when the first file lands |
| The checksum `upload` reports matches `new_checksum()` over the same bytes | The importer verifies every upload before moving it into place |

The importer's upload flow (upload to `_incoming/`, compare checksums, then move) uses only these methods, so it works on any backend that keeps them.

<details>
<summary>What S3 can't give as is</summary>

S3 has no rename (a move is a copy plus a delete), so the move that sends a photo to the trash needs delete permission on `/photos`, which is exactly what the no-delete service account withholds. An S3 backend would replace that guarantee with bucket versioning or object lock, so a delete is recoverable, and the safety model above would need rewriting for it. Checksums are simpler: S3 can verify a SHA-256 on upload. `pics reindex` and in-place import read the NAS as a mounted folder (`nas_mount`); an S3 backend would need the same folder view (for example through a mount) or a download step.

</details>
