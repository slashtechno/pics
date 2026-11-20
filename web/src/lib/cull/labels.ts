import type { Decision, PhotoOut } from './api';

/** `dot` is the Tailwind class for the decision's colour; the colours themselves are in app.css.
 *  `explain` is the button's tooltip: what applying this decision actually does to the files. */
export const DECISIONS: Record<Decision, { label: string; short: string; key: string; dot: string; explain: string }> = {
	undecided: { label: 'Undecided', short: 'Undecided', key: 'U', dot: 'bg-d-undecided', explain: 'No call yet' },
	keep_both: {
		label: 'Keep all',
		short: 'All',
		key: 'B',
		dot: 'bg-d-keep-both',
		explain: 'Keeps every file the photo has (the JPEG, the RAW, or both)'
	},
	keep_jpeg: {
		label: 'JPEG only',
		short: 'JPEG',
		key: 'J',
		dot: 'bg-d-keep-jpeg',
		explain: 'Sends the RAW to trash; everything shows this JPEG'
	},
	keep_raw: {
		label: 'RAW only',
		short: 'RAW',
		key: 'R',
		dot: 'bg-d-keep-raw',
		explain: 'Sends the JPEG to trash; guests see the JPEG the camera embeds inside the RAW'
	},
	reject: {
		label: 'Reject',
		short: 'Reject',
		key: 'X',
		dot: 'bg-d-reject',
		explain: 'Sends every file to the trash'
	}
};

export const hasJpeg = (p: PhotoOut) => p.files.some((f) => f.kind === 'jpeg' && f.state !== 'deleted');
export const hasRaw = (p: PhotoOut) => p.files.some((f) => f.kind === 'raw' && f.state !== 'deleted');
/** What a guest can see: the server's rule in share/access.py, mirrored for counts. */
export const isVisibleToGuests = (p: PhotoOut) => p.shared && p.decision !== 'reject';
export const isKept = (p: PhotoOut) => ['keep_both', 'keep_jpeg', 'keep_raw'].includes(p.decision);
/** Whether a photo can be shared: not rejected, and not in the trash (the server refuses both). */
export const canShare = (p: PhotoOut) => p.decision !== 'reject' && !isInTrash(p);
/** The other side of `isVisibleToGuests`, for the Unshared filter: a photo a guest still can't see and you
 *  haven't rejected — rejecting already unshares, and those aren't candidates for sharing anymore. */
export const isUnshared = (p: PhotoOut) => !p.shared && p.decision !== 'reject';
/** Some file of it is in the trash, though others may be live: what the In trash filter lists, so a partly trashed photo can be restored. Deliberately looser than `isInTrash`. */
export const hasTrashedFile = (p: PhotoOut) => p.files.some((f) => f.state === 'trashed');
/** Nothing of it is left on the NAS. Such a photo is frozen: it takes only Keep all (the restore) or Reject (changing
 *  your mind about a restore), and is left out of the figures. The same rule as `in_trash` and `live_photo()` in hub/trash/plan.py. */
export const isInTrash = (p: PhotoOut) => !p.files.some((f) => f.state === 'pending' || f.state === 'present');

/** Which files the photo has on the NAS right now. Trashed ones don't count: "In trash" says so already, and
 *  a photo applied as JPEG only should read "JPEG", not still claim a RAW. Null when nothing is left. */
export function filesLabel(p: PhotoOut): string | null {
	const has = (kind: string) => p.files.some((f) => f.kind === kind && (f.state === 'present' || f.state === 'pending'));
	const [jpeg, raw] = [has('jpeg'), has('raw')];
	return jpeg && raw ? 'RAW + JPEG' : jpeg ? 'JPEG' : raw ? 'RAW' : null;
}

export const exposureLabel = (p: PhotoOut) => (p.exposure === 'ok' ? null : p.exposure === 'under' ? 'Dark' : 'Bright');
export const trashLabel = (p: PhotoOut) => (hasTrashedFile(p) ? 'In trash' : null);

export const IN_TRASH_REFUSAL = 'This photo is in the trash. Restore it first';

/** Why the server would refuse this decision for this photo, or null if it's allowed. (A rating or share on a photo in the trash is refused too: `rate` and `canShare` carry that.) */
export function refusal(p: PhotoOut, d: Decision): string | null {
	if (isInTrash(p) && d !== 'keep_both' && d !== 'reject') return IN_TRASH_REFUSAL;
	if (d === 'keep_jpeg' && !hasJpeg(p)) return 'This photo has no JPEG, so it can\'t be JPEG only';
	if (d === 'keep_raw' && !hasRaw(p)) return 'This photo has no RAW, so it can\'t be RAW only';
	return null;
}

/** The photos a Restore would change: a file of theirs is in the trash and they are not already set to bring it back. */
export const restorable = (photos: PhotoOut[]) => photos.filter((p) => hasTrashedFile(p) && p.decision !== 'keep_both');

/** The decision that takes a restore back: it matches what is still on the NAS, so applying moves nothing. Reject when nothing is. */
export function leaveInTrashDecision(p: PhotoOut): Decision {
	const on = (kind: string) => p.files.some((f) => f.kind === kind && (f.state === 'present' || f.state === 'pending'));
	return on('jpeg') && on('raw') ? 'keep_both' : on('jpeg') ? 'keep_jpeg' : on('raw') ? 'keep_raw' : 'reject';
}

/** One button of a decision bar. `restore` is Keep all under the name a photo in the trash needs. */
export type Choice = { id: Decision | 'restore' | 'leave'; decision: Decision; label: string; key: string | null; dot: string; explain: string; pressed: boolean; disabled: boolean };

/**
 * The buttons for deciding these photos, in one place for the loupe and for a picked set. A button is disabled only
 * when every photo refuses it (`Cull.decide` skips the refusers one by one). Photos that are all in the trash take
 * just two decisions, so those are all it offers; in a mixed set, Restore is one more button that touches only the
 * photos with a file in the trash.
 */
export function choices(targets: PhotoOut[]): Choice[] {
	const all = (d: Decision) => targets.length > 0 && targets.every((p) => p.decision === d);
	const decision = (d: Decision): Choice => ({
		id: d,
		decision: d,
		label: DECISIONS[d].short,
		key: DECISIONS[d].key,
		dot: DECISIONS[d].dot,
		explain: DECISIONS[d].explain,
		pressed: all(d),
		disabled: !targets.length || targets.every((p) => refusal(p, d) !== null)
	});
	const restore = (label: string, key: string | null, pressed: boolean): Choice => ({
		...decision('keep_both'),
		id: 'restore',
		label,
		key,
		pressed,
		explain: 'Brings every file back from the trash when you apply'
	});
	if (targets.length && targets.every(isInTrash))
		return [
			restore('Restore', DECISIONS.keep_both.key, all('keep_both')),
			{ ...decision('reject'), id: 'leave', label: 'Leave in trash', explain: 'Keeps it in the trash' }
		];
	const base = (Object.keys(DECISIONS) as Decision[]).map(decision);
	const n = restorable(targets).length;
	return n ? [...base, restore(n > 1 ? `Restore ${n}` : 'Restore', null, false)] : base;
}

export type FilterId =
	| 'undecided'
	| 'flagged'
	| 'camera'
	| 'keep_both'
	| 'keep_jpeg'
	| 'keep_raw'
	| 'reject'
	| 'shared'
	| 'unshared'
	| 'bursts'
	| 'trash';

export const FILTERS: { id: FilterId; label: string; test: (p: PhotoOut) => boolean }[] = [
	{ id: 'undecided', label: 'Undecided', test: (p) => p.decision === 'undecided' },
	{ id: 'flagged', label: 'Flagged exposure', test: (p) => p.exposure !== 'ok' },
	{ id: 'camera', label: 'Rated in camera', test: (p) => p.camera_rating > 0 },
	{ id: 'keep_both', label: 'Keep all', test: (p) => p.decision === 'keep_both' },
	{ id: 'keep_jpeg', label: 'JPEG only', test: (p) => p.decision === 'keep_jpeg' },
	{ id: 'keep_raw', label: 'RAW only', test: (p) => p.decision === 'keep_raw' },
	{ id: 'reject', label: 'Rejected', test: (p) => p.decision === 'reject' },
	{ id: 'shared', label: 'Shared', test: isVisibleToGuests },
	{ id: 'unshared', label: 'Unshared', test: isUnshared },
	{ id: 'bursts', label: 'Bursts only', test: (p) => p.burst_size > 1 },
	{ id: 'trash', label: 'In trash', test: hasTrashedFile }
];

/** The photos that pass any of the chosen filters ("JPEG only" + "Keep all" shows both kinds); none chosen means all.
 *  Photos with nothing left on the NAS stay out of the grid unless "In trash" is chosen: that is where they are restored from. */
export function applyFilters(photos: PhotoOut[], ids: readonly FilterId[]): PhotoOut[] {
	const shown = ids.includes('trash') ? photos : photos.filter((p) => !isInTrash(p));
	const tests = FILTERS.filter((f) => ids.includes(f.id)).map((f) => f.test);
	return tests.length === 0 ? shown : shown.filter((p) => tests.some((test) => test(p)));
}
