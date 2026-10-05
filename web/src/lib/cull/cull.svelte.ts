import { SvelteMap, SvelteSet } from 'svelte/reactivity';
import { errorMessage } from '$lib/api/client';
import { notify } from '$lib/toast';
import { bulkUpdate, listPhotos, updatePhoto, type Decision, type PhotoOut } from './api';
import { buildEntries, entryPhoto, type Entry } from './entries';
import { FILTERS, DECISIONS, hasJpeg, isKept, refusal, type FilterId } from './labels';
import type { Sort } from '$lib/sort';
import { guard } from '$lib/guard.svelte';
import { photoExportUrl } from '$lib/export/api';
import { saveUrl } from '$lib/download';
import { plural } from '$lib/format';

type Patch = { decision?: Decision; rating?: number; shared?: boolean };

/** Everything the cull screen knows and does. Components read it; only methods here change it. */
export class Cull {
	photos = $state<PhotoOut[]>([]);
	filter = $state<FilterId>('all');
	cursor = $state<number | null>(null); // photo id
	anchor = $state<number | null>(null); // last plain click: where a shift-click range grows from
	picking = $state(false);
	selection = new SvelteSet<number>(); // photo ids picked by hand, while `picking` is on
	selectedPhotos = $derived(this.photos.filter((p) => this.selection.has(p.id)));
	expanded = new SvelteSet<number>(); // burst ids shown frame by frame
	loupe = $state(false);
	zoom = $state(false);
	autoAdvance = $state(true);
	coverPhotoId = $state<number | null>(null); // the photo standing for this event, for the badge
	coverIsPicked = $state(false); // whether that is a choice of yours or the event's own newest
	/** What `c` does. Set by the page: this screen has no business editing events itself. */
	onCover: ((photoId: number | null) => void) | null = null;
	/** Also set by the page: re-read the event. An edit here can change it behind our back — unsharing
	 *  or rejecting the cover hands it back to the event's own choice, server-side. */
	onEventEdited: (() => void) | null = null;
	columns = $state(1); // set by the grid, for ↑/↓
	loaded = $state(false);
	/** The event's own order, set by the page. The switch overrides it for this visit only: which order
	 *  a gallery opens in is an event setting, not something culling here should quietly rewrite. */
	defaultSort = $state<Sort>('best');
	sortOrder = $state<Sort | null>(null);
	sort = $derived(this.sortOrder ?? this.defaultSort);

	constructor(public eventId: number) {}

	filtered = $derived(this.photos.filter(FILTERS.find((f) => f.id === this.filter)!.test));
	entries = $derived(buildEntries(this.filtered, this.expanded));
	order = $derived(this.entries.map((e) => entryPhoto(e).id));
	current = $derived(this.photos.find((p) => p.id === this.cursor) ?? null);
	/** What the "mark undecided as JPEG only" and "share kept" bulk actions would change: the photos the filter shows. */
	jpegCandidates = $derived(this.filtered.filter((p) => p.decision === 'undecided' && hasJpeg(p)));
	shareCandidates = $derived(this.filtered.filter((p) => isKept(p) && !p.shared));
	counts = $derived(Object.fromEntries(FILTERS.map((f) => [f.id, this.photos.filter(f.test).length])));
	pendingFiles = $derived(this.photos.reduce((n, p) => n + p.files.filter((f) => f.state === 'pending').length, 0));
	/** Every frame of the current photo's burst, regardless of filter, for side-by-side comparison. */
	burst = $derived(
		this.current?.burst_id == null ? [] : this.photos.filter((p) => p.burst_id === this.current!.burst_id)
	);

	async load() {
		try {
			this.photos = await listPhotos(this.eventId, this.sort);
			this.loaded = true;
			if (this.cursor === null || !this.order.includes(this.cursor)) this.cursor = this.order[0] ?? null;
		} catch (e) {
			this.fail(e);
		}
	}

	/** Re-read the photos in the other order; the cursor stays on the photo it was on. */
	setSort(sort: Sort) {
		this.sortOrder = sort;
		return this.load();
	}

	setFilter(id: FilterId) {
		this.filter = id;
		if (this.cursor === null || !this.order.includes(this.cursor)) this.cursor = this.order[0] ?? null;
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
		this.onCover?.(this.coverIsPicked && this.cursor === this.coverPhotoId ? null : this.cursor);
	}

	startPicking() {
		this.picking = true;
		const here = this.entries.find((e) => entryPhoto(e).id === this.cursor);
		if (here) for (const p of Cull.photosOf(here)) this.selection.add(p.id);
		this.anchor = this.cursor;
	}

	/** A click on a tile, in the sense the tile has: in pick mode or with cmd/ctrl it takes the whole
	 *  thing the tile stands for, so a collapsed burst brings all its frames — the same set a shift
	 *  range or the decision keys act on. Already all in? All out. */
	pickEntry(entry: Entry) {
		this.picking = true;
		const photos = Cull.photosOf(entry);
		const all = photos.every((p) => this.selection.has(p.id));
		for (const p of photos) {
			if (all) this.selection.delete(p.id);
			else this.selection.add(p.id);
		}
		this.anchor = entryPhoto(entry).id;
	}

	/** Shift-click: everything between the anchor and `id` in the order on screen, added to the set. */
	extendTo(id: number) {
		const a = this.anchor === null ? -1 : this.order.indexOf(this.anchor);
		const b = this.order.indexOf(id);
		if (a < 0 || b < 0) {
			// One end is off screen (the filter changed under us): take the tile we were given.
			this.picking = true;
			this.selection.add(id);
			this.anchor = id;
			return;
		}
		this.picking = true;
		this.addRange(Math.min(a, b), Math.max(a, b));
	}

	selectAllVisible() {
		this.picking = true;
		this.addRange(0, this.entries.length - 1);
	}

	/** Entries and cursor positions are the same list, so photo positions index entries directly. */
	private addRange(from: number, to: number) {
		for (const entry of this.entries.slice(from, to + 1))
			for (const photo of Cull.photosOf(entry)) this.selection.add(photo.id);
	}

	/** What an entry stands for: a collapsed burst is all its frames, so a decision applies to the burst
	 *  rather than to one frame of it. */
	private static photosOf(entry: Entry): PhotoOut[] {
		return entry.kind === 'burst' ? entry.frames : [entryPhoto(entry)];
	}

	stopPicking() {
		this.picking = false;
		this.selection.clear();
		this.anchor = null;
	}

	move(delta: number) {
		if (!this.order.length) return;
		const i = this.cursor === null ? -1 : this.order.indexOf(this.cursor);
		const next = Math.max(0, Math.min(this.order.length - 1, (i < 0 ? 0 : i) + delta));
		this.cursor = this.order[next];
		this.anchor = this.cursor; // shift-click ranges from wherever the cursor landed, as in Finder
		this.zoom = false;
	}

	/** In the grid: one row. In the loupe: the next burst or lone photo. */
	moveRow(delta: number) {
		if (!this.loupe) return this.move(delta * this.columns);
		const i = this.order.indexOf(this.cursor ?? -1);
		const group = (id: number) => this.photos.find((p) => p.id === id)?.burst_id ?? `p${id}`;
		let j = i;
		while (j + delta >= 0 && j + delta < this.order.length && group(this.order[j + delta]) === group(this.order[i]))
			j += delta;
		this.move(j - i + delta);
	}

	toggleBurst(burstId: number) {
		if (this.expanded.has(burstId)) {
			// Collapsing hides the frames; if the cursor was on one, land it on the stack's cover.
			this.expanded.delete(burstId);
			const frames = this.photos.filter((p) => p.burst_id === burstId);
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
		saveUrl(photoExportUrl(p.id, 'full'));
		notify('success', `Downloading ${p.stem} full-res`);
	}

	/** What a key acts on: the hand-picked set while picking, else the photo under the cursor — so
	 *  "the current photo" means one thing here. A star is the exception: it is about the frame you are
	 *  looking at, and rating a whole set from one keypress is not something you would see coming. */
	private targets(): PhotoOut[] {
		if (this.picking && this.selection.size) return this.selectedPhotos;
		return this.current ? [this.current] : [];
	}

	decide(decision: Decision) {
		const targets = this.targets();
		if (!targets.length) return;
		const allowed = targets.filter((p) => !refusal(p, decision));
		if (allowed.length) this.change(allowed, { decision }, !this.picking && this.autoAdvance);
		if (allowed.length === targets.length) return;
		// One photo says why it can't. A set just counts them: the bar lists which ones were left.
		if (targets.length === 1) notify('error', refusal(targets[0], decision)!);
		else notify('info', `${targets.length - allowed.length} of ${plural(targets.length, 'photo')} can't be “${DECISIONS[decision].short}”`);
	}

	rate(rating: number) {
		if (this.current) this.change([this.current], { rating }, false);
	}

	/** Sharing is staged, never applied by a stray key: the bar applies it on purpose (A). */
	stagedShared = new SvelteMap<number, boolean>(); // photo id -> target shared value

	stageShare() {
		if (!this.picking || !this.selection.size) {
			// One photo toggles itself, and pressing again puts it back.
			const p = this.current;
			if (!p) return;
			if (p.decision === 'reject') return notify('error', "Rejected photos can't be shared");
			const next = this.stagedShared.get(p.id) ?? !p.shared;
			if (next === p.shared) this.stagedShared.delete(p.id);
			else this.stagedShared.set(p.id, next);
			return;
		}
		const picked = this.selectedPhotos;
		const allowed = picked.filter((p) => p.decision !== 'reject');
		if (!allowed.length) return notify('error', "Rejected photos can't be shared");
		if (allowed.length < picked.length)
			notify('info', `${plural(picked.length - allowed.length, 'rejected photo')} left alone`);
		// A set gets one instruction, not a per-photo flip: toggling each one on its own would unshare
		// half of a mixed pick without you asking. The bar above says which way it is going.
		const share = !allowed.every((p) => p.shared);
		for (const p of allowed) {
			if (share === p.shared) this.stagedShared.delete(p.id);
			else this.stagedShared.set(p.id, share);
		}
	}

	discardShare() {
		this.stagedShared.clear();
	}

	async applySharing() {
		const staged = [...this.stagedShared];
		this.stagedShared.clear();
		for (const value of [true, false]) {
			const targets = staged
				.filter(([, v]) => v === value)
				.map(([id]) => this.photos.find((p) => p.id === id))
				.filter((p): p is PhotoOut => Boolean(p));
			// A failed request puts its photos back in the staged set, so a retry has them.
			if (!(await this.change(targets, { shared: value }, false))) for (const p of targets) this.stagedShared.set(p.id, value);
		}
	}

	/** K: keep the current frame, reject the rest of its burst. */
	async keepOnlyThis() {
		const p = this.current;
		if (!p || this.burst.length < 2) return notify('info', 'K works on bursts: this photo is on its own');
		const others = this.burst.filter((f) => f.id !== p.id);
		await this.change([p], { decision: 'keep_both' }, false);
		await this.change(others, { decision: 'reject' }, false);
		notify('success', `Kept ${p.stem}, rejected ${plural(others.length, 'other frame')}`);
	}

	undecidedToJpeg() {
		return this.change(this.jpegCandidates, { decision: 'keep_jpeg' }, false);
	}

	shareAllKept() {
		return this.change(this.shareCandidates, { shared: true }, false);
	}

	/** Optimistic: show the change now, put it back if the server refuses. Returns whether it stuck. */
	private async change(targets: PhotoOut[], patch: Patch, advance: boolean): Promise<boolean> {
		if (!targets.length) return true;
		const before = new Map(targets.map((p) => [p.id, { ...p }]));
		const next = advance ? this.neighbour() : null;
		for (const p of targets) {
			Object.assign(p, patch);
			if (p.decision === 'reject') {
				p.shared = false; // the server does the same
				this.stagedShared.delete(p.id); // a staged share can't survive a rejection
			}
		}
		if (next !== null) this.cursor = next;
		else if (this.cursor !== null && !this.order.includes(this.cursor)) this.cursor = this.order[0] ?? null;
		try {
			if (targets.length === 1) await updatePhoto(targets[0].id, patch);
			else {
				const r = await bulkUpdate({ photo_ids: targets.map((p) => p.id), ...patch });
				if (r.skipped) await this.load(); // the server knows which ones it refused
			}
			// Editing the cover itself can hand the event's choice back (unshare, reject): re-read it.
			if (targets.some((p) => p.id === this.coverPhotoId)) this.onEventEdited?.();
			return true;
		} catch (e) {
			for (const p of targets) Object.assign(p, before.get(p.id));
			this.fail(e);
			return false;
		}
	}

	/** The photo to land on after the current one is decided (it may leave the filter). */
	private neighbour(): number | null {
		const i = this.order.indexOf(this.cursor ?? -1);
		if (i < 0) return null;
		return this.order[i + 1] ?? this.order[i - 1] ?? null;
	}

	private fail(e: unknown) {
		notify('error', errorMessage(e));
	}
}
