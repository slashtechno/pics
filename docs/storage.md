# Storage

pics keeps photos in [copyparty](https://github.com/9001/copyparty), in two volumes that one account can use differently. [copyparty.example.conf](../copyparty.example.conf) is a working setup to copy from.

| Volume | Holds | The pics account | Why |
|---|---|---|---|
| `/photos` | One folder per event, files as named at the source | `rwm`, no delete | Without `d`, copyparty refuses deletes, renames an upload instead of overwriting, and won't move onto an existing file. No bug in pics can destroy a photo here. |
| `/photos-trash` | Culled files in the same folders, prefixed with a file id | `rwmd` | The only place pics may delete. |

- pics sends only the password, so the account can have any name, and copyparty must not run with `--usernames`.
- Keep both volumes on the same filesystem, so a cull is a rename. Across two, copyparty copies; if the disk fills partway, the error says what to do.
- The no-delete rule is why pics uses copyparty: another process enforces it, so a bug in pics can't get around it.
- `Storage.delete()` in `storage/base.py` also refuses any path outside the trash volume, for every backend.
- The tests run the copyparty version pinned in `server/pyproject.toml`. When you upgrade your server, change that pin to match and run them.

## Uploads

An interrupted upload leaves a truncated file, which the pics account can't delete. So each file goes to `/photos/_incoming/` under a unique name, its checksum is compared with the one copyparty reports, and only then is it moved to its real name. A name that is already taken becomes `DSC_0005-<id>.JPG`. The hourly purge moves leftovers older than a day from `_incoming/` to the trash volume and deletes them after the trash's grace period; with `HUB_TRASH_DAYS=0` it doesn't run, and they stay.

A file the hub knows but copyparty doesn't hold yet is `pending`. Applying a cull skips pending files, and trashes nothing of a photo while a file its decision keeps is still pending.

Import the same folder again to finish a stopped import. To give up on it instead, use **Forget the unfinished uploads** in the event's **Apply decisions** sheet, which first says what it will do (`hub/events/pending.py`).

## Duplicates

A file is imported once, by its SHA-256, into any event. When the last file of a photo is purged from the trash, the photo and everything measured from it go, and only the hashes stay (`purged_files`), so importing the same card again doesn't bring rejects back. **Also import files I deleted before** on the import page brings them back as new photos.

## Decisions and the trash

| Decision | Kept | To trash |
|---|---|---|
| Undecided | everything | nothing |
| Keep all | every file | nothing |
| JPEG only | JPEG | RAW (about 78% of the space, on a Nikon Z 30) |
| RAW only | RAW | JPEG |
| Reject | nothing | every file |

Nothing moves until you apply. Apply shows what it will move, and the hub refuses if anything changed since: the plan's `token` names the exact files. Changing a decision and applying again moves files back. Trashed files are deleted for good after `HUB_TRASH_DAYS`, or when you press Empty trash.

A deleted gallery waits in the trash the same way and can be restored from the events page. If some of its files couldn't move, it stays visible, and deleting it again carries on.

### One operation at a time

Apply, Empty trash, and deleting or restoring a gallery run in the background, one at a time, and the hourly purge takes the same slot (`hub/trash/ops.py`). Otherwise emptying the trash during an apply could delete a photo you just asked back. The hub holds the progress in memory, so closing the page loses nothing; after a hub restart, running the operation again carries on.

### Photos with nothing left on the NAS

A photo whose files are all in the trash is frozen and left out of the event's figures (`in_trash` in `hub/trash/plan.py`). It takes only Keep all, shown as **Restore**, and Reject, shown as **Leave in trash**; both are under the **In trash** filter. A photo with one file left is not frozen.

## Previews

A photo is seen through its camera JPEG, else the JPEG embedded in its RAW. That one rule is `choose_source` in `analysis/preview.py`, and the cull screen, guests, exports and `pics reanalyze` all follow it. [export.md](export.md#photos-kept-as-raw-only) says how good the embedded one is.

Previews are caches and safe to delete. Each set is stamped with the file it was made from, and a sweep makes it again when that file changes (`hub/previews.py`, `hub/photos/reconcile.py`).

## Safe to re-run

| If this stops halfway | Running it again |
|---|---|
| Import | Skips registered files, finishes pending uploads, and recognises a file that was stored but never reported |
| `pics reindex` | Continues in the events it already created; known files are skipped |
| Apply, or deleting or restoring a gallery | Moves what's left; a move that finished before a crash is recorded, not retried |
| Empty trash, or the hourly purge | Deletes what's left; a file already gone counts as deleted |
| The `_incoming` sweep | Moves what's left; a taken name gets a numbered suffix |
| Database snapshot | Written under a temporary name and checked before it is kept; a damaged one is written again |

## Adding a backend

1. Add `storage/<name>.py` with a subclass of `Storage`. The method docstrings in `storage/base.py` say what each must do.
2. Return it from `open_storage()` in `storage/__init__.py`.
3. Add a factory for it to `BACKENDS` in `server/tests/test_storage_contract.py` and make every test there pass.
4. Add its settings to `config.py` and run `uv run --project server pics gen`.

What a backend must guarantee, each checked by those tests:

| Guarantee | Why it matters |
|---|---|
| `upload` never overwrites; a taken name gets a different path | A re-import can't replace an original |
| `move` onto an existing file fails and changes nothing | Apply and restore can't clobber a file |
| Nothing outside the trash volume can be deleted | A bug can't destroy a photo |
| A missing folder lists as empty | Folders appear when the first file lands |
| The checksum `upload` reports matches `new_checksum()` over the same bytes | The importer verifies every upload before moving it into place |

S3 can't offer the third one as is: it has no rename, so moving a photo to the trash needs delete permission on `/photos`. An S3 backend would have to rely on bucket versioning or object lock instead.
