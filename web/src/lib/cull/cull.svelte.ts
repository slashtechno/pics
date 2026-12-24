import { SvelteSet } from 'svelte/reactivity';
import { errorMessage } from '$lib/api/client';
import { notify } from '$lib/toast';
import { bulkUpdate, listPhotos, updatePhoto, type Decision, type PhotoOut } from './api';
import { buildEntries, entryPhoto, type Entry } from './entries';
import { LoadGate } from './load-gate';
import { restoreSteps, snapshotOf, UndoStack, type Restore, type Snapshot } from './undo';
import { step, stepGroup } from './navigation';
import { Selection } from './selection.svelte';
import { Staging } from './staging.svelte';
import { reconcile, type Resume } from './resume';
import { FILTERS, DECISIONS, applyFilters, canShare, hasJpeg, IN_TRASH_REFUSAL, isInTrash, isKept, leaveInTrashDecision, refusal, restorable, type FilterId } from './labels';
import type { Sort } from '$lib/sort';
import { guard } from '$lib/guard.svelte';
import { exportUrl, UNTOUCHED_JPEG, type ExportScope } from '$lib/export/api';
import { saveUrl } from '$lib/download';
import { plural } from '$lib/format';

type Patch = { decision?: Decision; rating?: number; shared?: boolean };

/** Everything the cull screen knows and does. Components read it; only methods here change it. */
export class Cull {
	photos = $state<PhotoOut[]>([]);
	/** The chosen filters; a photo shows if it passes any of them, and none chosen shows everything. */
	filters = $state<FilterId[]>([]);
	cursor = $state<number | null>(null); // photo id
	/** The hand-picked set; the getters below keep `cull.picking`, `cull.selection` and the rest readable. */
	private pick = new Selection({
		photos: () => this.photos,
		entries: () => this.entries,
		order: () => this.order,
		cursor: () => this.cursor
	});
	/** Sharing changes waiting for the bar to apply them. */
	private staging = new Staging({
		photos: () => this.photos,
		current: () => this.current,
		picked: () => (this.picking ? this.selectedPhotos : null),
		share: (targets, shared) => this.change(targets, { shared }, false),
		asOneStep: (label, photos, run) => this.asOneStep(label, photos, run)
	});
	expanded = new SvelteSet<number>(); // burst ids shown frame by frame
	loupe = $state(false);
	/** The Export dialog is open when this is set, starting on this scope: one dialog serves the header, the picked-photos bar and the loupe. */
	exportScope = $state<ExportScope | null>(null);
	/** Zoomed in past fit-to-screen (Z, pinch, double-click). Only the same burst keeps it while you step through frames. */
	zoom = $state(false);
	/** In a burst, show the current frame alone at fit-to-screen instead of the side-by-side comparison (F). Stays on while you step. */
	singleFrame = $state(false);
	autoAdvance = $state(true);
	coverPhotoId = $state<number | null>(null); // the photo standing for this event, for the badge
	coverIsPicked = $state(false); // whether that is a choice of yours or the event's own newest
	/** What `c` does. Set by the page: this screen has no business editing events itself. */
	onCover: ((photoId: number | null) => void) | null = null;
	/** Also set by the page: re-read the event. An edit here can change it behind our back — unsharing
	 *  or rejecting the cover hands it back to the event's own choice, server-side. */
	onEventEdited: (() => void) | null = null;
	/** Set by the grid: the tile one visual row up/down from a photo, by where tiles are on screen. */
	rowFinder: ((from: number, direction: 1 | -1) => number | null) | null = null;
	loaded = $state(false);
	/** Why the first load failed: there is no screen to keep then. Later failures are a toast. */
	loadError = $state('');
	/** The event's own order, set by the page. The switch overrides it for this visit only: which order
	 *  a gallery opens in is an event setting, not something culling here should quietly rewrite. */
	defaultSort = $state<Sort>('best');
	sortOrder = $state<Sort | null>(null);
	sort = $derived(this.sortOrder ?? this.defaultSort);

	constructor(public eventId: number) {}

	filtered = $derived(applyFilters(this.photos, this.filters));
	entries = $derived(buildEntries(this.filtered, this.expanded));
	/** One id per grid tile: what the grid's arrow keys and shift-ranges walk. A collapsed burst is its cover. */
	order = $derived(this.entries.map((e) => entryPhoto(e).id));
	/** One id per photo the filter shows, burst frames included: what the loupe walks, expanded or not. */
	frameOrder = $derived(this.filtered.map((p) => p.id));
	/** The list the cursor moves along right now. */
	navOrder = $derived(this.loupe ? this.frameOrder : this.order);
	/** The one grid tile Tab lands on (roving tabindex): the cursor's, or the first when the cursor is on a hidden burst frame. */
	tabStop = $derived(this.cursor !== null && this.order.includes(this.cursor) ? this.cursor : (this.order[0] ?? null));
	current = $derived(this.photos.find((p) => p.id === this.cursor) ?? null);
	/** What the "mark undecided as JPEG only" and "share kept" bulk actions would change: the photos the filter shows. */
	jpegCandidates = $derived(this.filtered.filter((p) => p.decision === 'undecided' && hasJpeg(p)));
	shareCandidates = $derived(this.filtered.filter((p) => isKept(p) && canShare(p) && !p.shared));
	/** What "Restore" in the bulk menu would bring back: only under the In trash filter, so a click can't undo the decisions already applied to the rest of the event. */
	restoreCandidates = $derived(this.filters.includes('trash') ? restorable(this.filtered) : []);
	/** The photos with a file on the NAS: what the header counts. The rest are the "In trash" filter's. */
	live = $derived(this.photos.filter((p) => !isInTrash(p)));
	/** What choosing each filter would list, so a filter's number is always the number of tiles it shows. */
	counts = $derived(Object.fromEntries(FILTERS.map((f) => [f.id, applyFilters(this.photos, [f.id]).length])));
	pendingFiles = $derived(this.photos.reduce((n, p) => n + p.files.filter((f) => f.state === 'pending').length, 0));
	/** Every frame of the current photo's burst, regardless of filter, for side-by-side comparison. */
	burst = $derived(
		this.current?.burst_id == null ? [] : this.photos.filter((p) => p.burst_id === this.current!.burst_id)
	);

	/** Resolves once every edit has reached the server: a read that must see them waits on this. */
	settled = () => this.gate.idle();

	/** Stale or edit-overlapping reads are dropped and re-run; every request that changes photos goes through `gate.edit`. */
	private gate = new LoadGate(() => void this.load());
	private undos = new UndoStack();

	async load() {
		const ticket = this.gate.begin();
		try {
			const photos = await listPhotos(this.eventId, this.sort);
			if (!this.gate.accept(ticket)) return;
			this.photos = photos;
			this.loaded = true;
			this.loadError = '';
			this.keepCursorListed();
		} catch (e) {
			if (!this.gate.isCurrent(ticket)) return;
			if (this.loaded) this.fail(e);
			else this.loadError = errorMessage(e);
		}
	}

	/** Re-read the photos in the other order; the cursor stays on the photo it was on. */
	setSort(sort: Sort) {
		this.sortOrder = sort;
		return this.load();
	}

	/** Where you are, for a reload to put back. Reads every piece of it, so an effect calling this re-runs when any changes. */
	snapshot(folder: string): Resume {
		return {
			folder,
			filters: [...this.filters],
			sort: this.sortOrder,
			cursor: this.cursor,
			loupe: this.loupe,
			expanded: [...this.expanded],
			picked: this.picking ? [...this.selection] : null,
			staged: [...this.stagedShared]
		};
	}

	/** Put a remembered screen back. Call once, after the first `load` (and with `sortOrder` set before it): what was
	 *  remembered is checked against the photos as they are now, so a photo that went away is simply not restored. */
	restore(saved: Resume) {
		const r = reconcile(saved, this.photos);
		this.filters = r.filters;
		for (const id of r.expanded) this.expanded.add(id);
		this.cursor = r.cursor ?? this.cursor;
		const at = this.current;
		// The cursor may be on a frame of a collapsed burst: open it so the grid has a tile there.
		if (at?.burst_id != null && this.filtered.includes(at) && !this.order.includes(at.id)) this.expanded.add(at.burst_id);
		this.staging.restore(r.staged);
		this.keepCursorListed();
		if (r.picked) {
			this.pick.restore(r.picked);
			this.pick.keepOnly(this.filtered);
		}
		if (r.loupe && this.cursor === r.cursor) this.openLoupe();
	}

	/** Add the filter to the chosen ones, or drop it if it is already chosen. */
	toggleFilter(id: FilterId) {
		this.filters = this.filters.includes(id) ? this.filters.filter((f) => f !== id) : [...this.filters, id];
		this.refilter();
	}

	clearFilters() {
		this.filters = [];
		this.refilter();
	}

	private refilter() {
		this.pick.keepOnly(this.filtered);
		this.keepCursorListed();
	}

	/** After the list changed under the cursor: if it no longer points at a listed photo, take the first. */
	private keepCursorListed() {
		if (this.cursor === null || !this.navOrder.includes(this.cursor)) this.cursor = this.navOrder[0] ?? null;
		this.leaveLoupeIfEmpty();
	}

	/** Nothing left to look at (the last photo of a filter was decided): don't leave a loupe flagged open
	 *  with no photo, which would pop up the moment the filter changes again. */
	private leaveLoupeIfEmpty() {
		if (this.current) return;
		this.loupe = false;
		this.zoom = false;
		this.singleFrame = false;
	}

	/** Mirror the event's cover fields, so the grid can mark the one that is showing. */
	coverFrom(cover: number | null, picked: boolean) {
		this.coverPhotoId = cover;
		this.coverIsPicked = picked;
	}

	/** The `c` key: the photo under the cursor becomes the event's cover, or — pressed on the cover
	 *  itself — the event goes back to choosing its own newest. */
	toggleCover() {
		if (this.cursor === null) return;
		if (this.current && isInTrash(this.current)) return notify('error', IN_TRASH_REFUSAL);
		this.onCover?.(this.coverIsPicked && this.cursor === this.coverPhotoId ? null : this.cursor);
	}

	get picking() {
		return this.pick.picking;
	}
	get anchor() {
		return this.pick.anchor;
	}
	set anchor(id: number | null) {
		this.pick.setAnchor(id);
	}
	get selection() {
		return this.pick.ids;
	}
	get selectedPhotos() {
		return this.pick.photos;
	}
	get stagedShared() {
		return this.staging.changes;
	}
	startPicking = () => {
		if (this.loupe) this.closeLoupe(); // the loupe would hide what's in the set
		this.pick.start();
	};
	pickEntry = (entry: Entry) => this.pick.pickEntry(entry);
	/** P: pick or unpick the photo under the cursor (entering pick mode if needed). */
	togglePickCursor() {
		if (this.loupe) this.closeLoupe(); // picking stays on the wall (see openLoupe)
		const entry = this.entries.find((e) => entryPhoto(e).id === this.cursor);
		if (entry) this.pick.pickEntry(entry);
	}
	selectAllVisible = () => {
		if (!this.loupe) this.pick.selectAllVisible(); // the loupe shows one photo, never the set
	};
	stopPicking = () => this.pick.stop();
	stageShare = () => this.staging.toggle();
	discardShare = () => this.staging.discard();
	applySharing = () => this.staging.apply();

	/** Put the cursor on a photo. Every cursor move from outside goes through here (or `move`). */
	goTo(id: number | null) {
		const burst = this.current?.burst_id;
		const sameBurst = burst != null && this.photos.find((p) => p.id === id)?.burst_id === burst;
		this.cursor = id;
		this.anchor = id; // shift-click ranges from wherever the cursor landed, as in Finder
		if (!(this.loupe && sameBurst)) this.zoom = false; // zoomed on one frame, the next frame of the burst opens framed the same, to compare focus
	}

	move(delta: number) {
		this.goTo(step(this.navOrder, this.photos, this.cursor, delta));
	}

	/** In the grid: one row. In the loupe: the next burst or lone photo. */
	moveRow(delta: number) {
		if (!this.loupe) {
			const to = this.cursor === null ? null : (this.rowFinder?.(this.cursor, delta < 0 ? -1 : 1) ?? null);
			return to === null ? undefined : this.goTo(to);
		}
		this.goTo(stepGroup(this.frameOrder, this.photos, this.cursor, delta < 0 ? -1 : 1));
	}

	openLoupe(zoom = false) {
		if (!this.current || this.picking) return; // picking stays on the wall: the loupe would hide what's in the set
		this.loupe = true;
		this.zoom = zoom;
		this.singleFrame = false;
	}

	/** Z: zoom the loupe in and out, or open it zoomed from the grid. */
	toggleZoom() {
		if (this.loupe) this.zoom = !this.zoom;
		else this.openLoupe(true);
	}

	/** F: a burst's current frame alone at fit-to-screen, or back to the comparison. Zoomed in, it first fits. A lone photo is always alone, so there is nothing to toggle. */
	toggleSingleFrame() {
		if (this.zoom) this.zoom = false;
		else if (this.burst.length > 1) this.singleFrame = !this.singleFrame;
	}

	/** The only way out of the loupe. The cursor may be on a frame of a collapsed burst, which the grid
	 *  has no tile for: open the burst so the grid shows where you were. */
	closeLoupe() {
		this.loupe = false;
		this.zoom = false;
		this.singleFrame = false;
		const burst = this.current?.burst_id;
		if (burst != null && this.cursor !== null && !this.order.includes(this.cursor)) this.expanded.add(burst);
		if (this.cursor !== null && !this.order.includes(this.cursor)) this.cursor = step(this.order, this.photos, this.cursor, 1);
	}

	/** Enter: a collapsed burst opens up; anything else opens the loupe. */
	activate() {
		const burst = this.entries.find((en) => en.kind === 'burst' && en.cover.id === this.cursor);
		if (burst?.kind === 'burst' && !this.loupe) this.toggleBurst(burst.burstId);
		else this.openLoupe();
	}

	/** Shift+arrow: move, and take everything between the anchor and where the cursor lands. */
	extendSelection(move: () => void) {
		if (!this.picking) {
			this.startPicking(); // anchors at the cursor
		}
		const restore = this.pick.keepRange();
		move();
		restore();
		if (this.cursor !== null) this.pick.extendTo(this.cursor);
	}

	/** Esc peels one layer: zoom, then a burst's single frame, then the loupe, then the picked set, then the burst under the cursor. */
	back() {
		const burst = this.current?.burst_id;
		if (this.zoom) this.zoom = false;
		else if (this.singleFrame) this.singleFrame = false;
		else if (this.loupe) this.closeLoupe();
		else if (this.picking) this.stopPicking();
		else if (burst != null && this.expanded.has(burst)) this.toggleBurst(burst);
	}

	/** Expand or collapse a burst from its chip or Collapse button: the cursor goes with you. */
	toggleBurstAt(burstId: number, photoId: number) {
		this.toggleBurst(burstId);
		if (this.expanded.has(burstId)) this.goTo(photoId);
	}

	toggleBurst(burstId: number) {
		if (this.expanded.has(burstId)) {
			// Collapsing hides the frames; if the cursor was on one, land it on the stack's cover.
			this.expanded.delete(burstId);
			const frames = this.filtered.filter((p) => p.burst_id === burstId); // the cover the grid will show
			const cover = frames.find((f) => f.burst_best) ?? frames[0];
			if (cover && this.current?.burst_id === burstId) this.cursor = cover.id;
		} else {
			this.expanded.add(burstId);
		}
	}

	/** Space: expand or collapse the burst the cursor is on, wherever it sits (grid or loupe). */
	toggleBurstOfCurrent() {
		const b = this.current?.burst_id;
		if (b == null) return notify('info', 'This photo is not part of a burst');
		this.toggleBurst(b);
	}

	/** One press of E: one full-res file, not a row of them if the key is held down. */
	private exportGuard = guard(1500);

	/** E: download the current photo full-res, decisions respected (same rules as the export dialog). */
	exportCurrent() {
		const p = this.current;
		if (!p) return;
		if (!this.exportGuard.press()) return;
		if (p.decision === 'reject') return notify('error', 'Rejected photos can\'t be exported');
		if (!p.files.some((f) => f.state === 'present'))
			return notify('error', 'Not on the NAS yet — wait for its upload (a RAW-only photo exports the RAW\'s built-in JPEG)');
		saveUrl(exportUrl(this.eventId, UNTOUCHED_JPEG, { ids: [p.id] }));
		notify('success', `Downloading ${p.stem} full-res`);
	}

	/** What a key acts on: the hand-picked set while picking, else the photo under the cursor — so
	 *  "the current photo" means one thing here. A star is the exception: it is about the frame you are
	 *  looking at, and rating a whole set from one keypress is not something you would see coming. */
	targets = $derived<PhotoOut[]>(this.picking ? this.selectedPhotos : this.current ? [this.current] : []); // an empty set is an empty target, never the unseen cursor

	decide(decision: Decision) {
		const targets = this.targets;
		if (!targets.length) return;
		const allowed = targets.filter((p) => !refusal(p, decision));
		if (allowed.length) void this.change(allowed, { decision }, !this.picking && this.autoAdvance, DECISIONS[decision].short);
		if (allowed.length === targets.length) return;
		// One photo says why it can't. A set just counts them: the bar lists which ones were left.
		if (targets.length === 1) notify('error', refusal(targets[0], decision)!);
		else notify('info', `${targets.length - allowed.length} of ${plural(targets.length, 'photo')} can't be “${DECISIONS[decision].short}”`);
	}

	/** Bring back the photos in the trash among these (the set or the photo under the cursor by default). Everything else is left alone. */
	restoreFromTrash(photos: PhotoOut[] = this.targets) {
		const back = restorable(photos);
		if (!back.length && photos.length) return notify('info', 'Already set to come back', 'Apply decisions moves the files');
		void this.change(back, { decision: 'keep_both' }, false, 'Restore');
	}

	/** Take a restore back before it is applied: each photo goes back to the decision that matches what is on the NAS now. */
	async leaveInTrash(photos: PhotoOut[]) {
		const groups: Partial<Record<Decision, PhotoOut[]>> = {};
		for (const p of photos) (groups[leaveInTrashDecision(p)] ??= []).push(p);
		await this.asOneStep('Leave in trash', photos, async () => {
			for (const [decision, group] of Object.entries(groups)) await this.change(group, { decision: decision as Decision }, false);
		});
	}

	rate(rating: number) {
		if (!this.current) return;
		if (isInTrash(this.current)) return notify('error', IN_TRASH_REFUSAL);
		void this.change([this.current], { rating }, false, 'rating');
	}

	/** K: keep the current frame, reject the rest of its burst. */
	async keepOnlyThis() {
		const p = this.current;
		if (!p || this.burst.length < 2) return notify('info', 'K works on bursts: this photo is on its own');
		if (isInTrash(p)) return notify('error', IN_TRASH_REFUSAL);
		const frames = this.burst;
		const others = frames.filter((f) => f.id !== p.id);
		// One undo entry for the whole burst, and one even if the second request fails: what the first one changed is undoable too.
		await this.asOneStep('Keep only this frame', frames, async () => {
			if (!(await this.change([p], { decision: 'keep_both' }, false))) return; // keep_both = every file, so a one-file frame is fine
			await this.change(others, { decision: 'reject' }, false);
		});
	}

	undecidedToJpeg() {
		return this.change(this.jpegCandidates, { decision: 'keep_jpeg' }, false, 'JPEG only');
	}

	/** "Share N kept": staged like any other share, so one button can't publish a whole event unreviewed. */
	shareAllKept() {
		this.staging.stage(this.shareCandidates, true);
		notify('info', `${plural(this.shareCandidates.length, 'photo')} staged to share`, 'Nothing is shared until you apply');
	}

	/** Optimistic: show the change now, put it back if the server refuses. Returns whether it stuck. */
	private async change(targets: PhotoOut[], patch: Patch, advance: boolean, label: string | null = null): Promise<boolean> {
		if (!targets.length) return true;
		const undoTo = snapshotOf(targets);
		const before = new Map(targets.map((p) => [p.id, { ...p }]));
		const unstaged: [number, boolean][] = [];
		for (const p of targets) {
			Object.assign(p, patch);
			if (p.decision === 'reject') {
				p.shared = false; // the server does the same
				// a staged share can't survive a rejection
				const staged = this.stagedShared.get(p.id);
				if (staged !== undefined) unstaged.push([p.id, staged]);
				this.stagedShared.delete(p.id);
			}
		}
		// Land on the nearest photo still listed: `step` finds it whether or not the edit took the cursor's photo out.
		if (advance || (this.cursor !== null && !this.navOrder.includes(this.cursor)))
			this.cursor = step(this.navOrder, this.photos, this.cursor, 1);
		this.leaveLoupeIfEmpty();
		this.pick.keepOnly(this.filtered);
		try {
			await this.gate.edit(async () => {
				const skipped = await this.send(targets.map((p) => p.id), patch);
				if (skipped) this.gate.reloadAfterEdits(); // the server knows which ones it refused
			}, true); // the rollback below may also undo a newer edit of the same photo that did land
			// Editing the cover itself can hand the event's choice back (unshare, reject): re-read it.
			if (targets.some((p) => p.id === this.coverPhotoId)) this.onEventEdited?.();
			if (label) this.remember(label, undoTo, targets.length);
			return true;
		} catch (e) {
			for (const p of targets) Object.assign(p, before.get(p.id));
			this.staging.restore(unstaged);
			this.fail(e);
			return false;
		}
	}

	/** Run edits that should undo together: one entry (and one Undo toast) for everything `run` changed. */
	private async asOneStep(label: string, photos: PhotoOut[], run: () => Promise<void>) {
		const before = snapshotOf(photos);
		await run();
		const changed = new Set(restoreSteps(before, photos).flatMap((s) => s.ids));
		if (changed.size) this.remember(label, before, changed.size);
	}

	/** Send one patch for these photos; true when the server skipped some. (Bulk can't carry a rating, so a rating goes photo by photo.) */
	private async send(ids: number[], patch: Patch): Promise<boolean> {
		if (ids.length === 1 || patch.rating !== undefined) {
			for (const id of ids) await updatePhoto(id, patch);
			return false;
		}
		const r = await bulkUpdate({ photo_ids: ids, ...patch });
		return Boolean(r.skipped);
	}

	/** Keep an undo entry; a change to several photos also says so, with the way back in the toast. */
	private remember(label: string, before: Snapshot, count: number) {
		this.undos.push({ label, before });
		if (count > 1)
			notify('success', `${label}: ${plural(count, 'photo')}`, undefined, {
				id: 'undo',
				action: { label: 'Undo', onClick: () => void this.undo() }
			});
	}

	/** Files moved: what an undo would put back may now be in the trash, where a photo only takes a restore. */
	filesMoved() {
		this.undos.clear();
	}

	/** ⌘Z: put back what the last edit changed (decision, rating, shared), as the fewest requests. */
	async undo() {
		const entry = this.undos.pop();
		if (!entry) return notify('info', 'Nothing to undo');
		const photos = this.photos.filter((p) => entry.before.has(p.id));
		const steps: Restore[] = restoreSteps(entry.before, photos);
		if (!steps.length) return notify('info', `${entry.label} was already put back`);
		const byId = new Map(photos.map((p) => [p.id, p]));
		for (const { ids, patch } of steps) for (const id of ids) Object.assign(byId.get(id)!, patch);
		const first = steps[0].ids[0];
		if (this.navOrder.includes(first)) this.goTo(first);
		this.keepCursorListed();
		this.pick.keepOnly(this.filtered);
		try {
			// If it fails half way, part of the undo landed: re-read to show what the server has.
			await this.gate.edit(async () => {
				for (const { ids, patch } of steps) await this.send(ids, patch);
			}, true);
			if (photos.some((p) => p.id === this.coverPhotoId)) this.onEventEdited?.();
			notify('info', `Undid ${entry.label}`, undefined, { id: 'undo' });
		} catch (e) {
			this.fail(e);
		}
	}

	private fail(e: unknown) {
		notify('error', errorMessage(e), undefined, { id: 'cull-error' }); // one toast, however often a poll fails
	}
}
