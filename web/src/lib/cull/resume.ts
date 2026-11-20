import { FILTERS, type FilterId } from './labels';
import type { PhotoOut } from './api';
import type { Sort } from '$lib/sort';

/** Where you were in an event when the tab went away: enough to put the screen back, nothing that changes photos
 *  (decisions are on the server) and nothing transient (undo history, zoom). Kept per event in sessionStorage. */
export type Resume = {
	folder: string; // the event's own folder: an id is reused once an event is purged, so it alone can't say whose memory this is
	filters: FilterId[];
	sort: Sort | null; // the visit's override only; null: the event's own order
	cursor: number | null;
	loupe: boolean;
	expanded: number[]; // burst ids shown frame by frame
	picked: number[] | null; // null: not picking
	staged: [number, boolean][]; // photo id -> the shared value waiting to be applied
};

export const resumeKey = (eventId: number) => `pics:cull:${eventId}`;

const FILTER_IDS = new Set<string>(FILTERS.map((f) => f.id));
const isIds = (v: unknown): v is number[] => Array.isArray(v) && v.every((n) => Number.isInteger(n));

/** What was stored, if it is in the shape this code writes; anything else (an older version, a hand edit) is no memory at all. */
export function parseResume(raw: unknown): Resume | null {
	if (!raw || typeof raw !== 'object') return null;
	const r = raw as Record<string, unknown>;
	const cursor = r.cursor === null || Number.isInteger(r.cursor) ? (r.cursor as number | null) : undefined;
	const staged = Array.isArray(r.staged) && r.staged.every((s) => Array.isArray(s) && Number.isInteger(s[0]) && typeof s[1] === 'boolean');
	const ok =
		Array.isArray(r.filters) &&
		(r.sort === null || r.sort === 'best' || r.sort === 'time') &&
		typeof r.folder === 'string' &&
		cursor !== undefined &&
		typeof r.loupe === 'boolean' &&
		isIds(r.expanded) &&
		(r.picked === null || isIds(r.picked)) &&
		staged;
	return ok ? { ...(r as Resume), filters: (r.filters as unknown[]).filter((f): f is FilterId => FILTER_IDS.has(f as string)) } : null;
}

/** Keep only what still makes sense against the photos as they are now: photos can have been deleted, rejected or moved
 *  between bursts since. A staged share on a photo that is now rejected, or already has that value, is dropped. */
export function reconcile(saved: Resume, photos: PhotoOut[]): Resume {
	const byId = new Map(photos.map((p) => [p.id, p]));
	const bursts = new Set(photos.flatMap((p) => (p.burst_id == null ? [] : [p.burst_id])));
	const cursor = saved.cursor !== null && byId.has(saved.cursor) ? saved.cursor : null;
	const picked = saved.picked?.filter((id) => byId.has(id)) ?? null;
	return {
		...saved,
		cursor,
		loupe: saved.loupe && cursor !== null && picked === null, // the loupe and a picked set never show together
		expanded: saved.expanded.filter((id) => bursts.has(id)),
		picked,
		staged: saved.staged.filter(([id, shared]) => {
			const p = byId.get(id);
			return p !== undefined && p.decision !== 'reject' && p.shared !== shared;
		})
	};
}
